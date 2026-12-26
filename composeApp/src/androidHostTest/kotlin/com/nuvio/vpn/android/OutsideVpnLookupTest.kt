package com.nuvio.vpn.android

import com.nuvio.app.features.livetv.sports.OutsideVpn
import okhttp3.Dns
import org.junit.Assert.assertEquals
import org.junit.Test
import java.net.InetAddress
import java.net.UnknownHostException

/** With the VPN's server out of reach, the normal lookup finds nothing: it goes into the tunnel. */
class OutsideVpnLookupTest {

    private val address = InetAddress.getByAddress(byteArrayOf(203.toByte(), 0, 113, 7))
    private fun dns(answer: (String) -> List<InetAddress>) = object : Dns {
        override fun lookup(hostname: String) = answer(hostname)
    }

    @Test
    fun scoresAreLookedUpUnderTheVpn() {
        val deadTunnel = dns { throw UnknownHostException(it) }

        assertEquals(listOf(address), OutsideVpn.lookup(deadTunnel) { listOf(address) }.lookup("scores.example"))
    }

    @Test
    fun withNoVpnTheNormalLookupIsUsed() {
        assertEquals(listOf(address), OutsideVpn.lookup(dns { listOf(address) }) { null }.lookup("scores.example"))
    }
}
