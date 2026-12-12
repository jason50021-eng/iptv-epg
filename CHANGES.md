# Guide change log

Each change lists what it does, what we expected, and how to undo it.
Restore points are git branches; see "Safety and rollback" in CLAUDE.md.

## 2026-12-12: Showtime Showcase and IFC listings were one day late
Restore point before this change: `restore-code-2026-12-12-1536` / `restore-guide-2026-12-12-1536`.
Why: Jason saw "Old School" listed on Showtime Showcase while a Christmas movie played. Both channels' guides showed
tomorrow's schedule today: TV Insider and ontvtonight's own page list Total Recall / Office Christmas Party / Guns Up
on Showcase today, and Stripes / Spaceballs / Uncle Buck on IFC, but our guide had those on Dec 13. On screen Dec 12
3:30 PM CT: IFC played Uncle Buck (guide said Stripes); Showtime Extreme matched (control). Cause: the ontvtonight grab
for these two channels comes out exactly 24 hours late (each day's page starts with the previous night's 11 PM show and
everything after it gets the next day's date). Being a day ahead made it look like the "furthest ahead" source, so it won.
What changed (build.py, DAY_LATE_CHANNELS + fix_day_late): for these two channels, ontvtonight and tvguide.com
listings move back 24 hours before the source is picked. If the channel has a source from another site (directv,
epgshare...), a listing source is only moved when that lines up better, so it switches itself off if the sites fix
the bug. Showcase has no other site, so its move is always made. Nothing else changes.
Follow-up the same day (4:05 PM CT): the first version only moved ontvtonight and checked it against tvguide.com,
but tvguide.com turned out to be a day late too, so the check blocked the fix (build log: "0 fixes") and Showcase
lost today's listings. Second version above treats both sites as suspect and checks only against other sites.
Expected: Showcase and IFC match what is on screen after the rebuild and TiviMate's next guide update. All other
channels unchanged. A read-only check of the ~91 channels that do not use tvpassport follows, to see if others need it.
To undo: `git revert` this commit on main, then run "Build TV guide" (or push restore-guide-2026-12-12-1536 to `guide`).

## 2026-11-08: WGN 9 Chicago (weekly check)
Why: "USA WGN 9 CHICAGO" was matched to the old WGN America listing, which no longer has shows, so it was blank.
What changed (matching/match.py MANUAL): it now matches tvpassport's "WGN Chicago (LOCAL)". Nothing else changes
(local test: same 1916 entries with and without the change, only this channel's source differs).
Expected: WGN 9 Chicago gets listings after the next build.
To undo: `git revert` this commit on main, then run "Build TV guide".

## 2026-11-20: Paramount West uses Showtime West listings
Restore point before this change: `restore-code-2026-11-20-2035` / `restore-guide-2026-11-20-2035`.
Why: the provider's "USA Paramount West" stream actually carries Showtime West. Checked Nov 20 at 8:25 PM CT: it played
Se7en, the same as "USA Paramount+ with SHOWTIME (West)", while Paramount Network's real schedule had Tommy Boy.
What changed (matching/match.py MANUAL): "USA Paramount West" now gets Showtime West listings, not Paramount East +3h.
Expected: only that one channel changes. Real Paramount Network is on "USA Paramount East UHD" (listings correct).
Watch: if the provider fixes that stream to real Paramount West, remove the MANUAL line. The Sunday check compares it.
To undo: `git revert` this commit on main, then run "Build TV guide".

## 2026-11-07: "May have ended" label
Why: providers give only a start time, so end times are estimates. SEC Nation showed "Ended" while still on air.
What changed (events.py): for 2 hours after a game's estimated end the guide shows "May have ended: X",
then "Ended: X". Nothing else changes.
Expected: fewer wrong "Ended" labels on shows and games that run long.
To undo: `git revert` this commit on main, then run "Update game listings".

## 2026-11-07: Game Channels Update
Restore point before this change: `restore-code-2026-11-07-0944` / `restore-guide-2026-11-07-0944`.

What changed (events.py, guide.yml):
- Game channels in more groups now get listings, not only names starting with "USA": NCAAF, NCAAB, NCAA women's
  basketball, NJCAA, FloSports, DAZN, Soccer Special Events, Pay Per View Events, PPV-MMA/Boxing/WWE/UFC, Lacrosse,
  Tennis, Golf, College Baseball, Softball, NBA G League, Rugby, Cycling, Handball, Motorsports, Canada Sportsnet+.
- New time formats understood: "@ 6 Nov 07:00 PM ET" and "(11.6 7:00 PM ET)".
- No more blank game channels: "Up next: X" before the start, X during it, "Ended: X" after it until the provider
  renames the channel, the event name all day when no time is given, "No event scheduled" for empty slots.
- Old-name protection: each game channel is also listed under its last 2 names, so a TiviMate channel list
  that is a couple of hours old still finds the listing.
- Regular channels (locals, cable, movies) are not touched.

Expected: about 1,060 game channels with listings (was about 560); regular channels identical; guide about 1% bigger.
TiviMate setting done the same day: playlist update every 2 hours plus on app start (was every 24 hours).

To undo: `git revert` this commit on main, then run "Update game listings" (or wait for the hourly run).
