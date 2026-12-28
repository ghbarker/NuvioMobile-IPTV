package com.nuvio.app.features.livetv.media

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class MusicServerAddressTest {
    @Test
    fun httpAndHttpsServersAreBothAccepted() {
        assertEquals("http://192.168.1.20:4533/", serverBase(" http://192.168.1.20:4533 "))
        assertEquals("http://music.example/dav/", serverBase("http://music.example/dav/"))
        assertEquals("https://music.example/sub/", serverBase("https://music.example/sub"))
    }

    @Test
    fun addressesThatCarrySecretsOrAreNotWebAddressesAreRefused() {
        listOf(
            "ftp://music.example/",
            "music.example",
            "http://user:secret@music.example/",
            "http://music.example/?token=1",
            "http://music.example/#part",
        ).forEach { assertTrue(runCatching { serverBase(it) }.isFailure, it) }
    }
}
