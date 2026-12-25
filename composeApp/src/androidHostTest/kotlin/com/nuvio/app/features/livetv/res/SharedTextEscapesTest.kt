package com.nuvio.app.features.livetv.res

import java.io.File
import org.junit.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/**
 * The shared text files are not Android resources: a quote or an apostrophe written with a
 * backslash shows the backslash on screen.
 */
class SharedTextEscapesTest {
    private val escaped = Regex("""(?<!\\)(\\\\)*\\["'?@]""")
    private val text = Regex("""<(?:string|item)\b[^>]*>(.*?)</(?:string|item)>""", RegexOption.DOT_MATCHES_ALL)

    @Test fun noTextShowsAStrayBackslash() {
        val root = listOf("src/commonMain/composeResources", "composeApp/src/commonMain/composeResources")
            .map(::File).firstOrNull { it.isDirectory }
        assertTrue(root != null, "The shared text files were not found from ${File("").absolutePath}")
        val files = root!!.walkTopDown().filter { it.extension == "xml" && it.parentFile.name.startsWith("values") }.toList()
        assertTrue(files.size > 30)
        val found = files.flatMap { file ->
            text.findAll(file.readText()).filter { escaped.containsMatchIn(it.groupValues[1]) }
                .map { "${file.parentFile.name}/${file.name}: ${it.groupValues[1].take(60)}" }.toList()
        }
        assertEquals(emptyList(), found)
    }
}
