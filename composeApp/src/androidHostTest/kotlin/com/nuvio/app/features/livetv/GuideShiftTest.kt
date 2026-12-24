package com.nuvio.app.features.livetv

import com.nuvio.app.features.livetv.data.LiveTvRepository
import com.nuvio.app.features.livetv.model.EpgProgram
import com.nuvio.app.features.livetv.ui.shownProgramsIn
import io.mockk.*
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Test
import kotlin.test.*

class GuideShiftTest {
    @After fun cleanup() = unmockkObject(LiveTvRepository)

    @Test fun listingsAreAskedForInGuideTimeAndShownAtClockTime() = runBlocking {
        mockkObject(LiveTvRepository)
        coEvery { LiveTvRepository.programsIn(any(), any(), any()) } returns
            mapOf("ch" to listOf(EpgProgram(startMs = 10_000, stopMs = 20_000, title = "Show")))

        val shown = shownProgramsIn(listOf("ch"), 3_600_000 + 10_000, 3_600_000 + 20_000, 3_600_000)

        coVerify { LiveTvRepository.programsIn(listOf("ch"), 10_000, 20_000) }
        assertEquals(listOf(3_610_000L to 3_620_000L), shown.getValue("ch").map { it.startMs to it.stopMs })
    }
}
