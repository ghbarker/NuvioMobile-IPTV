package com.nuvio.app.features.livetv

import com.nuvio.app.features.livetv.data.LiveTvPreferences
import com.nuvio.app.features.livetv.model.Reminder
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals

class ReminderProfilesTest {
    private val start = 1_900_000_000_000L
    private val first = Reminder("pl|a|A", "A", "Show A", start)
    private val second = Reminder("pl|b|B", "B", "Show B", start + 60_000L)

    @BeforeTest
    fun emptyStore() {
        LiveTvPreferences.installPersistence(load = { null }, save = {})
        LiveTvPreferences.onProfileChanged(1)
    }

    @AfterTest
    fun backToTheFirstProfile() = LiveTvPreferences.onProfileChanged(1)

    @Test
    fun aReminderSetOnAnotherProfileIsStillFound() {
        LiveTvPreferences.onProfileChanged(2)
        LiveTvPreferences.addReminder(second)
        LiveTvPreferences.onProfileChanged(1)
        LiveTvPreferences.addReminder(first)

        assertEquals(listOf(first, second), LiveTvPreferences.allReminders())
        assertEquals(listOf(first), LiveTvPreferences.currentUserState().reminders)
    }

    @Test
    fun oneThatHasRungGoesFromEveryProfile() {
        LiveTvPreferences.addReminder(first)
        LiveTvPreferences.onProfileChanged(2)
        LiveTvPreferences.addReminder(first)
        LiveTvPreferences.addReminder(second)

        LiveTvPreferences.removeReminderEverywhere(first.channelKey, first.startMs)

        assertEquals(listOf(second), LiveTvPreferences.allReminders())
    }

    @Test
    fun aDeletedProfilesRemindersGoWithIt() {
        LiveTvPreferences.onProfileChanged(2)
        LiveTvPreferences.addReminder(second)
        LiveTvPreferences.onProfileChanged(1)

        LiveTvPreferences.forgetProfileReminders(2) { it }

        assertEquals(emptyList(), LiveTvPreferences.allReminders())
    }
}
