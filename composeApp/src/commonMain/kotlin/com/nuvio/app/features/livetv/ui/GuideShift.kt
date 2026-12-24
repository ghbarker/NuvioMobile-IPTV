package com.nuvio.app.features.livetv.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nuvio.app.features.livetv.data.LiveTvPreferences
import com.nuvio.app.features.livetv.data.LiveTvRepository
import com.nuvio.app.features.livetv.data.NowNext
import com.nuvio.app.features.livetv.model.EpgProgram

/*
 * The "guide offset" setting (it arrives with sync or a restored backup) moves every listing on
 * screen. The stored guide keeps the provider's times: reads ask in guide time and what comes
 * back is moved here, as Home, Sports, catch-up and recordings already do.
 */

@Composable
internal fun rememberGuideShiftMs(): Long {
    val settings by LiveTvPreferences.settings.collectAsStateWithLifecycle()
    return settings.epgOffsetMinutes * 60_000L
}

internal fun EpgProgram.shiftedBy(ms: Long): EpgProgram = if (ms == 0L) this else copy(startMs = startMs + ms, stopMs = stopMs + ms)

internal fun List<EpgProgram>.shiftedBy(ms: Long): List<EpgProgram> = if (ms == 0L) this else map { it.shiftedBy(ms) }

internal fun Map<String, List<EpgProgram>>.shiftedBy(ms: Long): Map<String, List<EpgProgram>> =
    if (ms == 0L) this else mapValues { it.value.shiftedBy(ms) }

/** [LiveTvRepository.programsIn] for a span of clock time, with the listings at their shown times. */
internal suspend fun shownProgramsIn(keys: Collection<String>, fromMs: Long, toMs: Long, shiftMs: Long): Map<String, List<EpgProgram>> =
    LiveTvRepository.programsIn(keys, fromMs - shiftMs, toMs - shiftMs).shiftedBy(shiftMs)

/** What's on at [nowMs] on the clock, and next, at their shown times. */
internal suspend fun shownNowNext(keys: Collection<String>, nowMs: Long, shiftMs: Long): Map<String, NowNext> {
    val rows = LiveTvRepository.displayedNowNext(keys, nowMs - shiftMs)
    return if (shiftMs == 0L) rows else rows.mapValues { (_, row) -> NowNext(row.now?.shiftedBy(shiftMs), row.next?.shiftedBy(shiftMs)) }
}
