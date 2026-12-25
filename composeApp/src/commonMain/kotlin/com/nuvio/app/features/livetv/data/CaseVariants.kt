package com.nuvio.app.features.livetv.data

/**
 * The ways [word] is likely to be written, for a database search that only ignores case for
 * unaccented Latin letters: "été" also has to find "Été", and "новости" "Новости".
 */
internal fun caseVariants(word: String): List<String> {
    if (word.all { it.code < 128 }) return listOf(word)
    val lower = word.lowercase()
    val words = lower.split(' ').joinToString(" ") { w -> w.replaceFirstChar { it.uppercaseChar() } }
    return listOf(word, lower, lower.uppercase(), lower.replaceFirstChar { it.uppercaseChar() }, words).distinct()
}
