package com.nuvio.app.features.livetv.sports

import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response

/** Test build only, never for a pull request: asks a small server on the test computer for the games. */
internal object MadeUpGames : Interceptor {
    private val local = OkHttpClient()

    override fun intercept(chain: Interceptor.Chain): Response {
        val asked = chain.request()
        val url = asked.url.newBuilder().scheme("http").host("127.0.0.1").port(8124).build()
        return local.newCall(asked.newBuilder().url(url).build()).execute()
    }
}
