#!/usr/bin/env python3
"""Evidence-branch exact-SHA compile and selected-JUnit proof. No publication actions."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import stat
import subprocess
import time
import xml.etree.ElementTree as ET

FORK = "ghbarker/NuvioMobile-IPTV"
REF = "refs/heads/docs/mobile-parity-proof-20261201"
ROBOLECTRIC_MIRROR = "https://maven-central.storage-download.googleapis.com/maven2/"
VPN_CLASSES = ["com.nuvio.vpn.android.VpnAndroidTest", "com.nuvio.vpn.android.VpnConnectionReadinessTest"]
SHA = re.compile(r"[0-9a-f]{40}")
HOST = re.compile(r"com\.nuvio\.app(?:\.[A-Za-z_$][A-Za-z0-9_$]*)+")
SDK_PACKAGES = ["platforms;android-37.1", "platforms;android-36", "build-tools;36.0.0", "ndk;29.0.14206865", "cmake;3.22.1"]


def require(value, message):
    if not value:
        raise ValueError(message)


def validate_entry(value):
    require(isinstance(value, dict) and set(value) == {"id", "sha", "hostSelectors", "vpn"}, "Unexpected matrix entry keys")
    require(type(value["id"]) is int and 1 <= value["id"] <= 28, "ID must be an integer from1 to28")
    require(isinstance(value["sha"], str) and SHA.fullmatch(value["sha"]), "Full lowercase40-character SHA required")
    require(type(value["vpn"]) is bool, "VPN flag must be a JSON boolean")
    selectors = value["hostSelectors"]
    require(isinstance(selectors, list) and len(selectors) <= 128, "Host selectors must be a bounded array")
    require(all(isinstance(x, str) and len(x) <= 256 and HOST.fullmatch(x) for x in selectors), "Only exact Host class selectors are accepted")
    require(len(selectors) == len(set(selectors)), "Duplicate Host selector")
    require(selectors or value["vpn"], "A non-VPN entry must select Host tests")
    return {"id": value["id"], "sha": value["sha"], "hostSelectors": sorted(selectors), "vpn": value["vpn"]}


def validate_matrix(raw):
    require(len(raw.encode("utf-8")) <= 65536, "Dispatch input is too large")
    values = json.loads(raw)
    require(isinstance(values, list) and 1 <= len(values) <= 28, "Matrix must contain1 to28 entries")
    entries = [validate_entry(x) for x in values]
    require(len({x["id"] for x in entries}) == len(entries), "Duplicate PR ID")
    return sorted(entries, key=lambda x: x["id"])


def environment_guard():
    require(os.environ.get("GITHUB_REPOSITORY") == FORK, "Driver is restricted to the review fork")
    require(os.environ.get("GITHUB_REF") == REF, "Dispatch only from the evidence branch")
    require(platform.system() == "Linux", "Actual Linux filesystem/JUnit execution required")
    require(SHA.fullmatch(os.environ.get("GITHUB_SHA", "")), "Evidence workflow commit is not pinned")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def inventory(repo):
    paths = git(repo, "ls-files", "--cached", "--others", "--exclude-standard", "-z").decode("utf-8").split("\0")
    result = []
    for name in sorted(set(x for x in paths if x)):
        path = repo / name
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            item = {"path": name, "kind": "symlink", "target": os.readlink(path)}
        else:
            require(stat.S_ISREG(info.st_mode), "Nonregular source entry: " + name)
            item = {"path": name, "kind": "file", "sha256": digest(path), "bytes": info.st_size}
        result.append(item)
    return result


def run_logged(args, cwd, log, env, timeout, input_text=None):
    require(all(isinstance(x, str) and "\x00" not in x for x in args), "Invalid command argument")
    started = time.time_ns()
    with log.open("xb") as stream:
        process = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
                                   stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            process.communicate(input=None if input_text is None else input_text.encode(), timeout=timeout)
        except BaseException:
            # Only the new process group created by this exact invocation is retired.
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=15)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
            raise
    return {"arguments": args, "exitCode": process.returncode, "startedNs": started, "finishedNs": time.time_ns(), "log": log.name}


def observed_file(path, since_ns):
    before = path.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode) and before.st_size > 0, "Missing/empty regular artifact: " + str(path))
    require(before.st_ino > 0 and before.st_mtime_ns >= since_ns, "Artifact is not fresh on the actual Linux filesystem: " + str(path))
    sha = digest(path)
    after = path.stat(follow_symlinks=False)
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns), "Artifact changed during hashing")
    return {"file": path.name, "sha256": sha, "bytes": before.st_size, "device": before.st_dev, "inode": before.st_ino,
            "mtimeNs": before.st_mtime_ns, "ctimeNs": before.st_ctime_ns}


def junit_gate(directory, expected, output, since_ns):
    require(len(expected) == len(set(expected)) and expected, "Expected JUnit class set is empty/duplicate")
    files = sorted(directory.glob("TEST-*.xml"))
    require(files, "No fresh JUnit XML reports")
    suites, cases_seen = {}, set()
    output.mkdir(parents=True, exist_ok=False)
    for path in files:
        require(path.resolve().is_relative_to(directory.resolve()) and not path.is_symlink(), "Foreign JUnit path")
        proof = observed_file(path, since_ns)
        root = ET.parse(path).getroot()
        require(root.tag == "testsuite", "Unexpected JUnit root")
        name = root.get("name", "")
        require(name in expected and name not in suites, "Unexpected/duplicate JUnit class: " + name)
        tests, cases = int(root.get("tests", "-1")), root.findall("testcase")
        require(tests > 0 and tests == len(cases), "JUnit counter differs from actual testcase nodes: " + name)
        for attr in ("failures", "errors", "skipped"):
            require(int(root.get(attr, "0")) == 0, "JUnit " + attr + " in " + name)
        for case in cases:
            require(case.get("classname") == name and case.get("name"), "JUnit testcase class/name mismatch")
            identity = (name, case.get("name"))
            require(identity not in cases_seen, "Duplicate testcase identity")
            cases_seen.add(identity)
            require(not any(case.find(tag) is not None for tag in ("failure", "error", "skipped")), "Failed/error/skipped actual testcase")
        suites[name] = {"class": name, "cases": tests, "xml": proof}
        shutil.copyfile(path, output / path.name)
    require(set(suites) == set(expected), "Missing selected JUnit classes: " + ", ".join(sorted(set(expected) - set(suites))))
    return {"classes": sorted(suites), "cases": sum(x["cases"] for x in suites.values()), "failures": 0, "errors": 0, "skipped": 0,
            "suites": [suites[k] for k in sorted(suites)]}


def safe_environment():
    env = os.environ.copy()
    # No workflow secrets are supplied. Discard ambient auth/key overrides too.
    for name in list(env):
        if name in {"GITHUB_TOKEN", "GH_TOKEN", "ACTIONS_RUNTIME_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "SENTRY_AUTH_TOKEN"} or name.startswith(("NUVIO_SUPABASE_", "LIVETV_")):
            env.pop(name)
    env.update(TZ="America/New_York", GOMAXPROCS="2", CMAKE_BUILD_PARALLEL_LEVEL="2", GOTOOLCHAIN="go1.27.3",
               NUVIO_GO=shutil.which("go") or "go", NUVIO_SUPABASE_URL="https://example.invalid", NUVIO_SUPABASE_ANON_KEY="public-ci-placeholder",
               NUVIO_SUPABASE_FALLBACK_URL="", TMDB_API_KEY="", SENTRY_DSN="", LIVETV_APP_KEY="", LIVETV_TESTER_KEY="")
    return env


def run_entry(repo, output, entry):
    environment_guard()
    repo, output = repo.resolve(), output.resolve()
    require(not output.is_relative_to(repo), "Evidence must stay outside product checkout")
    require(not output.exists(), "Preserve earlier job evidence")
    output.mkdir(parents=True)
    require(git(repo, "rev-parse", "HEAD").decode().strip() == entry["sha"], "Checkout does not match exact requested commit")
    require(not git(repo, "status", "--porcelain").strip(), "Fresh exact-SHA source must be clean")
    result = {"id": entry["id"], "sourceHead": entry["sha"], "evidenceHead": os.environ["GITHUB_SHA"],
              "driverSha256": digest(Path(__file__)), "input": entry, "passed": False, "sourcePreserved": False,
              "nativeInstrumentationExecuted": False, "artifactPolicy": "JUnit XML, build logs, source proof and APK hashes; no APK uploads"}
    before = inventory(repo)
    write_json(output / "source-before.json", before)
    write_json(output / "input.json", result)
    env, commands, apk_paths = safe_environment(), [], []
    try:
        sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or "")
        require(sdk.is_absolute() and sdk.is_dir(), "Hosted Android SDK is missing")
        local = repo / "local.properties"
        require(not local.exists(), "Do not overwrite existing local.properties")
        ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "--quiet", "local.properties"])
        require(ignored.returncode == 0, "SDK-only local.properties must be ignored")
        local.write_text("sdk.dir=" + str(sdk).replace("\\", "\\\\").replace(":", "\\:") + "\n", encoding="utf-8")
        result["localPropertiesSha256"] = digest(local)
        result["runtimeConfiguration"] = "SDK-only ignored file; fixed public example.invalid/placeholder environment; optional keys empty"
        sdkmanager = sdk / "cmdline-tools/latest/bin/sdkmanager"
        if not sdkmanager.is_file():
            located = shutil.which("sdkmanager")
            require(located, "sdkmanager is missing from hosted SDK")
            sdkmanager = Path(located)
        commands.append(run_logged([str(sdkmanager), "--sdk_root=" + str(sdk), "--licenses"], repo, output / "sdk-licenses.log", env, 300, "y\n" * 100))
        require(commands[-1]["exitCode"] == 0, "SDK license acceptance failed")
        commands.append(run_logged([str(sdkmanager), "--sdk_root=" + str(sdk), *SDK_PACKAGES], repo, output / "sdk-install.log", env, 900))
        require(commands[-1]["exitCode"] == 0, "Required SDK/NDK/CMake installation failed")
        commands.append(run_logged(["java", "-version"], repo, output / "java-version.log", env, 30))
        require(commands[-1]["exitCode"] == 0 and re.search(r'version "21[.\"]', (output / "java-version.log").read_text()), "JDK21 required")
        commands.append(run_logged([env["NUVIO_GO"], "version"], repo, output / "go-version.log", env, 30))
        require(commands[-1]["exitCode"] == 0 and "go1.27.3 " in (output / "go-version.log").read_text(), "Go1.27.3 required")
        app_dir = repo / "androidApp/build/intermediates/apk/full/debug"
        test_dir = repo / "androidApp/build/intermediates/apk/androidTest/full/debug"
        host_dir = repo / "composeApp/build/test-results/testAndroidHostTest"
        vpn_dir = repo / "vpn-android/build/test-results/testDebugUnitTest"
        require(not list(app_dir.glob("*.apk")) and not list(test_dir.glob("*.apk")) and not list(host_dir.glob("*.xml")) and not list(vpn_dir.glob("*.xml")), "Unexpected old APK/JUnit outputs")
        init = output.parent / ("test-settings-" + str(entry["id"]) + ".init.gradle")
        require(not init.exists(), "Preserve prior test configuration")
        init.write_text("""import org.gradle.api.tasks.testing.Test
import org.gradle.api.artifacts.repositories.MavenArtifactRepository
settingsEvaluated { settings ->
    settings.pluginManagement.repositories.withType(MavenArtifactRepository).each { repository ->
        def centralHost = repository.url.host?.toLowerCase(java.util.Locale.ROOT)
        if (centralHost == 'repo.maven.apache.org' || centralHost == 'repo1.maven.org') {
            repository.setUrl('__PARITY_ROBOLECTRIC_MIRROR__')
        }
    }
    settings.dependencyResolutionManagement.repositories {
        exclusiveContent {
            forRepository {
                maven {
                    name = 'ParityRobolectricNativeMirror'
                    url = '__PARITY_ROBOLECTRIC_MIRROR__'
                }
            }
            filter { includeModule('org.robolectric', 'nativeruntime-dist-compat') }
        }
    }
}
allprojects {
    tasks.withType(Test).configureEach {
        maxHeapSize = '3g'
        enableAssertions = true
        ignoreFailures = false
        failFast = false
        filter.failOnNoMatchingTests = true
        reports.junitXml.required = true
        systemProperty 'user.timezone', 'America/New_York'
        systemProperty 'user.language', 'en'
        systemProperty 'user.country', 'US'
        systemProperty 'robolectric.dependency.repo.url', '__PARITY_ROBOLECTRIC_MIRROR__'
    }
}
""".replace('__PARITY_ROBOLECTRIC_MIRROR__', ROBOLECTRIC_MIRROR), encoding="utf-8")
        result["testSettingsSha256"] = digest(init)
        result["dependencyMirrorRouting"] = {
            "pluginManagementCentralRouting": {
                "sourceHosts": ["repo.maven.apache.org", "repo1.maven.org"],
                "repository": ROBOLECTRIC_MIRROR,
                "existingMavenRepositoriesOnly": True,
                "urlOnlyPreservesOrderAndFilters": True,
            },
            "gradleRepositoryScope": "settings.dependencyResolutionManagement.repositories.exclusiveContent",
            "gradleExclusiveModule": "org.robolectric:nativeruntime-dist-compat",
            "gradleExclusiveModuleRepository": ROBOLECTRIC_MIRROR,
            "robolectricRuntimeSystemProperty": "robolectric.dependency.repo.url",
            "robolectricRuntimeRepository": ROBOLECTRIC_MIRROR,
            "testInitSha256": result["testSettingsSha256"],
            "dependencyVersionsChanged": False,
        }
        common = ["-Pnuvio.android.distribution=full", "-Pnuvio.ios.distribution=appstore", "-Pandroid.injected.build.abi=x86_64",
                  "--max-workers=2", "--no-daemon", "--no-configuration-cache", "--console=plain", "--stacktrace", "--rerun-tasks",
                  "-Dorg.gradle.jvmargs=-Xmx6144m -Dfile.encoding=UTF-8 -Duser.timezone=America/New_York -Duser.language=en -Duser.country=US",
                  "-Pkotlin.compiler.execution.strategy=in-process", "--init-script", str(init)]
        args = ["bash", str(repo / "gradlew"), ":androidApp:assembleFullDebug", ":androidApp:assembleFullDebugAndroidTest"]
        if entry["hostSelectors"]:
            args.append(":composeApp:testAndroidHostTest")
            for selector in entry["hostSelectors"]:
                args.extend(["--tests", selector])
        commands.append(run_logged(args + common, repo, output / "mobile-build.log", env, 4500))
        require(commands[-1]["exitCode"] == 0, "Full app/test APK compilation or selected Host execution failed")
        started = commands[-1]["startedNs"]
        apps, tests = list(app_dir.glob("*.apk")), list(test_dir.glob("*.apk"))
        require(len(apps) == 1 and len(tests) == 1, "Expected one full-debug app APK and one instrumentation APK")
        apk_paths = [apps[0], tests[0]]
        result["apks"] = [dict(observed_file(path, started), kind=kind, abi="x86_64") for kind, path in (("app", apps[0]), ("androidTest", tests[0]))]
        if entry["hostSelectors"]:
            result["host"] = junit_gate(host_dir, entry["hostSelectors"], output / "junit/host", started)
        else:
            result["host"] = {"classes": [], "cases": 0, "reason": "Explicit VPN-only entry"}
        if entry["vpn"]:
            args = ["bash", str(repo / "gradlew"), ":vpn-core:verifyVpnCore", ":vpn-android:testDebugUnitTest"]
            for selector in VPN_CLASSES:
                args.extend(["--tests", selector])
            commands.append(run_logged(args + common, repo, output / "vpn-build.log", env, 900))
            require(commands[-1]["exitCode"] == 0, "VPN verification failed")
            sentinels = re.findall(r"(?m)^VPN core: ([0-9]+) checks passed\.\s*$", (output / "vpn-build.log").read_text())
            require(len(sentinels) == 1 and int(sentinels[0]) > 0, "Missing/duplicate/nonpositive VPN-core sentinel")
            result["vpnCoreChecks"] = int(sentinels[0])
            result["vpnAndroid"] = junit_gate(vpn_dir, VPN_CLASSES, output / "junit/vpn", commands[-1]["startedNs"])
        result["checksPassed"] = True
    except BaseException as error:
        result["checksPassed"] = False
        result["error"] = type(error).__name__ + ": " + str(error)
    finally:
        result["commands"] = commands
        try:
            after = inventory(repo)
            write_json(output / "source-after.json", after)
            current_head = git(repo, "rev-parse", "HEAD").decode().strip()
            dirty = git(repo, "status", "--porcelain").decode().strip()
            result["sourcePreserved"] = before == after and current_head == entry["sha"] and not dirty
            result["sourceAfterHead"], result["gitStatusAfter"] = current_head, dirty
            if "testSettingsSha256" in result:
                require(digest(init) == result["testSettingsSha256"], "Test init configuration changed after its proof")
                result["testSettingsPreserved"] = True
            for path, proof in zip(apk_paths, result.get("apks", [])):
                require(digest(path) == proof["sha256"], "Final APK changed after its proof")
        except BaseException as error:
            result["checksPassed"] = False
            result["sourcePreservationError"] = str(error)
        # Keep actual reports on failures too; never copy APKs or arbitrary output.
        try:
            for label, rel in (("host", "composeApp/build/test-results/testAndroidHostTest"), ("vpn", "vpn-android/build/test-results/testDebugUnitTest")):
                target = output / "junit" / label
                for xml in sorted((repo / rel).glob("TEST-*.xml")):
                    if xml.is_file() and not xml.is_symlink() and xml.resolve().is_relative_to(repo):
                        target.mkdir(parents=True, exist_ok=True)
                        if not (target / xml.name).exists():
                            shutil.copyfile(xml, target / xml.name)
        except BaseException as error:
            result["checksPassed"] = False
            result["reportCopyError"] = str(error)
        result["passed"] = bool(result.get("checksPassed") and result["sourcePreserved"])
        result["finishedUtc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        write_json(output / "result.json", result)
    print(json.dumps({"id": entry["id"], "sha": entry["sha"], "passed": result["passed"], "sourcePreserved": result["sourcePreserved"]}))
    return 0 if result["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run"))
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    environment_guard()
    if args.mode == "prepare":
        entries = validate_matrix(os.environ.get("PARITY_MATRIX_JSON", ""))
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write("matrix=" + json.dumps({"include": entries}, separators=(",", ":")) + "\n")
            output.write("count=" + str(len(entries)) + "\n")
        print("Validated exact-SHA entries: " + ", ".join(str(x["id"]) for x in entries))
        return 0
    require(args.repo and args.output, "Explicit source/output paths required")
    return run_entry(args.repo, args.output, validate_entry(json.loads(os.environ.get("PARITY_ENTRY_JSON", ""))))


if __name__ == "__main__":
    raise SystemExit(main())
