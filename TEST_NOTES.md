# Test build notes

<!--
What's changed on dev since the last test build. When Build Test App's "What changed" box is left
empty, the test build uses this list (headings with nothing under them are left out), and then
removes the lines it used, so the next test build only shows what's new since. Add lines under the
headings as changes land on dev. Typing in the box uses the box instead and leaves this file alone.
-->

## Live TV

- DRM channels from playlists added before the update now play (each playlist is read once more after updating); quoted User-Agent lines are read correctly
- Backups now find copies of a channel even when playlists space its name differently (e.g. "itv1" and "itv 1"); also used for series recording backup channels
- Multiview opened from the player while watching a game's add-on stream keeps that stream playing in the first pane (it used to be dropped, leaving the panes empty)

## Recordings

- A recording that finishes after dropping out of the list is saved as finished (no longer shows as failed on the next start); a recording deleted while it records stays deleted

## Faster and lighter

## Sports

## Other

- Home: hold an On Demand card for Details, "Remove from Home", or "Remove from Continue Watching" on Continue Watching On Demand
- Uses less memory: channels you've renamed or renumbered no longer make the app keep two copies of every channel
- Home: rows no longer disappear (leaving only Continue Watching) a few seconds after opening the app
- Favorites and your own groups follow Name (A–Z) / Number sort again; once you rearrange one in Manage channels, that list keeps your order (picking a sort again on the TV puts them back on it)
- Long-press Favorites or one of your own groups: new "Sort by name (A–Z)" puts that list in A–Z order (you can still rearrange it afterwards)
