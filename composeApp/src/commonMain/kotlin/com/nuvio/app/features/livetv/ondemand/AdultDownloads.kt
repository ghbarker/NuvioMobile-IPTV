package com.nuvio.app.features.livetv.ondemand

import com.nuvio.app.features.livetv.data.LiveTvDirs
import com.nuvio.app.features.livetv.data.LiveTvFiles
import com.nuvio.app.features.livetv.data.liveTvJson
import kotlinx.serialization.builtins.SetSerializer
import kotlinx.serialization.builtins.serializer

/**
 * Which downloads are adult titles, by video id. Downloads are shared by every profile and the
 * entry itself doesn't say, so a profile that locks adult content looks it up here.
 */
internal object AdultDownloads {
    private const val FILE = "adult_downloads.json"
    private val format = SetSerializer(String.serializer())
    private var cached: Set<String>? = null

    fun all(): Set<String> = cached ?: runCatching {
        LiveTvFiles.readSmall(LiveTvDirs.STATE, FILE)?.let { liveTvJson.decodeFromString(format, it) }
    }.getOrNull().orEmpty().also { cached = it }

    fun note(videoId: String, adult: Boolean) {
        val before = all()
        val after = if (adult) before + videoId else before - videoId
        if (after == before) return
        cached = after
        runCatching {
            LiveTvFiles.writeSmall(LiveTvDirs.STATE, "$FILE.tmp", liveTvJson.encodeToString(format, after))
            LiveTvFiles.replace(LiveTvDirs.STATE, "$FILE.tmp", FILE)
        }
    }

    /** Read the file again next time. */
    fun forget() { cached = null }
}
