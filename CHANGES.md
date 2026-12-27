# Guide change log

Each change lists what it does, what we expected, and how to undo it.
Restore points are git branches; see "Safety and rollback" in CLAUDE.md.

## 2026-12-27 (Sunday check): weekend Good Morning America tripwire, retry on a failed download
Why: the Christmas build (Dec 25) was held back: 81 "local stations at the wrong time", 79 of them ABC stations whose
weekend Good Morning America (Sat/Sun morning) was titled plainly "Good Morning America". The tripwire only allowed that
title on weekdays, so correct listings looked wrong. The Dec 26 match job also failed on a one-off 503 from GitHub while
downloading iptv-org's channels.csv (the previous matching was kept, as designed).
What changed:
- selfcheck.py: a show is fine when any tripwire rule for its title allows the slot; new rule allows Good Morning America
  on Sat/Sun 5-11 AM local. Weekday limits unchanged (tested: GMA at 2 PM or weekday 11 AM still trips; Monday Night
  Football on Tuesday still trips). Gate limits not changed.
- guide.yml: the channels.csv download retries 4 times before failing.
Expected: no more holds from weekend GMA; nightly tripwire count near 0. Listings themselves unchanged.
Undo: git revert this commit and rerun the build.

## 2026-12-22 (9:40 PM CT): self-checking guide, extra sources, "If this freezes" line
Restore point before this change: `restore-code-2026-12-22-2058` / `restore-guide-2026-12-22-2058`.
State it holds: whole-guide time fix live, 0 known wrong local stations, 54 matched channels blank. Known good.
Why: every past failure came from trusting one website. Jason wanted the guide to check itself, not be fixed channel by channel.
What changed:
- extra_grab.py (new) + "extra" job: the provider's own guide, epg.pw and open-epg.com (its page allows one download a day
  per file; do not run it often). epg.pw's times are 8 hours late; each site's clock is measured nightly, and a site whose
  clock cannot be confirmed on 80% of shared channels is not used.
- selfcheck.py (new): one vote per website; blanks filled from the extra guides, last night's guide, the East feed or the
  network's own schedule; tripwires (Monday Night Football only on Monday...); the "If this freezes" line.
- gate.py (new): holds the guide back (exit 3, the run shows as failed) when too many local stations are wrong or too many
  channels are voted down. The last good guide stays up. Numbers of the last good night: matching/last-good.json.
- AUTO_SWITCH = False in selfcheck.py: outvoted channels are only reported. Turn on after a week of good reports.
- matching/gen.py asks tvpassport only for channels nothing else covers (59, was 1,233). It answered again.
- Movie titles with a year now match the same title without one; doubled entries removed.
Tested on the test-guide branch: channels with listings 2,244 -> 2,341, none lost, 0 wrong locals. The guide of 7:29 PM
replayed through the check was held back (462 wrong stations).
To undo: revert the merge on main and run "Build TV guide" (or push restore-guide-2026-12-22-2058 to `guide` for the file alone).

## 2026-12-22 (7:29 PM CT): whole-guide time fix (a day late and an hour or more early)
Restore point before this change: `restore-code-2026-12-22-1929` / `restore-guide-2026-12-22-1929`.
State it holds: History West / East UHD fixed by hand; hundreds of local stations still a day late and/or 1-3 hours early.
Why: Jason saw Monday Night Football (Dec 21, 7:15 PM CT) listed on KTBS Dec 22 at 6:15 PM CT. Two causes, one source:
1. Day: a page on ontvtonight.com often opens with the show from the evening before ("10:50 pm 2026-12-21" on the Dec 22
   page). iptv-org's grabber dates that row Dec 22 and everything after it Dec 23. This was also the real cause of the
   Showcase, IFC (Dec 12) and History (Dec 22) problems.
2. Hours: ontvtonight times are local and were corrected only by comparing with tvpassport, which has blocked us since
   Dec 13. Corrections fell from 345 stations to 5.
What changed:
- grab-fixes/ontvtonight.py (new): corrects the dates in the grabber before it runs. Changes nothing if iptv-org
  changes the grabber.
- build.py fix_ontvtonight_times (replaces calibrate_lineups): compares each station with every other site, not only
  tvpassport; remembers the hours in matching/ontvtonight-offsets.json; West cable feeds nothing can confirm get +3h;
  moves a station back a day if it is still clearly a day off.
- build.py DAY_LATE_CHANNELS removed (Showcase, IFC, History): the cause is fixed, so moving them again would be wrong.
- build.py drop_wrong_sources (new): ignores a source with another station's shows. Found: tvpassport's "USA Network" is
  KMPT, a Korean pop channel.
- audit.py (new): daily check of ABC/NBC/CBS/FOX stations against their network, added to report.md.
- guide.yml: "test" option builds to the test-guide branch and leaves the live guide alone.
Tested on a full test build: confirmed wrong local stations 292 -> 0, 946 match their network, 83 could not be checked;
no channel lost listings. IFC, The Movie Channel, HDNet Movies, Paramount, truTV, USA and ABC checked against TV Insider/abc.com.
Not confirmed (only one source, no way to check from here): AMC, CMT, HBO Movies, MTV2, Oxygen, POP, Smithsonian, Travel
and VH1 West are listed as true West feeds (+3h). If one plays the East feed, add its guide id to EAST_STREAMS in build.py.
To undo: revert this commit on main and run "Build TV guide" (or push restore-guide-2026-12-22-1929 to `guide` for the file alone).

## 2026-12-22 (7:12 PM CT): History West and History East UHD listings were one day late
Restore point before this change: `restore-code-2026-12-22-1912` / `restore-guide-2026-12-22-1912`.
State it holds: everything through the Dec 20 Sunday check; Showcase, IFC and EPIX fixes working; "USA History Channel"
correct; History West and History East UHD still one day late.
Why: Jason saw The Curse of Oak Island on "USA History West" while the guide said American Godfathers: The Five Families
(Monday night's lineup). TV Insider's Dec 22 schedule matches what our guide had on Dec 23 for both channels.
Same ontvtonight bug as Showcase and IFC.
Feed check: Jason compared "USA History West" with "USA History Channel" on screen at 7:08 PM CT and they appear to be the
same, so the provider's "West" stream is the East feed. No 3-hour shift.
What changed (build.py DAY_LATE_CHANNELS): added history-west.jm and history-east-uhd.jm (24 hours back). The same move was
applied directly to tonight's published guide so it did not have to wait for the nightly build.
Expected: both channels match "USA History Channel" (Dec 22: Work to the Bone 7 PM, On the Button 8 PM CT). No other
channel changes.
Watch: if the stream becomes a true West feed, set a +3h shift for it. If ontvtonight fixes its dates, these two will
show yesterday's schedule: remove them from the list.
To undo: `git revert` this commit on main, then run "Build TV guide" (or, for the guide file alone, push
restore-guide-2026-12-22-1912 to `guide`; the next nightly build uses the code on main).

## 2026-12-20 (Sunday check): tvpassport slowed down, status saving fixed, game day fix
Why (tvpassport): since the Dec 13 build, tvpassport.com answers "429 too many requests" to about 90% of
requests (about 4,400 of 4,932 per night, was 4). Other sources covered most channels, but about 50 channels that
only tvpassport carries had no listings (NBC Seattle KING, WGN 9 Chicago, UP TV, GAC Family, PBS Kids, Revolt,
beIN Sports 3-8, True Crime Network...), and many others lost descriptions/artwork.
What changed (guide.yml): tvpassport grab uses 1 connection with a 1 second delay (was 5 connections, no delay).
The grab now takes much longer; the previous guide stays up until the new one is published.
Why (status): since Dec 18 status.txt/report.md were not saved ("status not saved"): when main had moved on,
`git pull --rebase` failed with "empty ident name" (the bot name was only given to `git commit`).
What changed (guide.yml): set the bot's git name/email before committing in the match and publish jobs.
Why (games): Saturday NFL games (Seahawks at Eagles 5 PM, Bears at Bills 8 PM, Dec 19) were still on NFL Sunday
705/706 on Sunday morning. Names have only a clock time, so 705 was re-dated to Sunday 5 PM ("Up next").
What changed (events.py): the start worked out for a game name is remembered (an XML comment in the guide) and
kept while the name stays the same; a newly posted name prefers a day whose game is not over yet.
Expected: more channels with listings after the next build; status.txt/report.md updated daily again; game
channels no longer move a finished game to the next day.
To undo: `git revert` the commit(s) on main, then run "Build TV guide".
Result (tvpassport): the slow grab took 1.5 hours and 3,806 of 4,932 requests still failed; channels with data went
1896 -> 1891. Reverted the same day to 5 connections (the status and game fixes stay). tvpassport seems to block
GitHub's servers no matter the speed; the ~50 tvpassport-only channels stay blank until it lets us back in.
Also (events.py): the provider renamed empty slot 716 to "USA NFL Sunday 716" (no colon), so it had no listing.
Names like "USA NFL Sunday 716" / "USA NBA 05" with nothing after them now count as empty game slots
("No event scheduled"). Undo: `git revert` that commit, then run "Update game listings".

## 2026-12-12 (4:15 PM CT): IFC day-late fix finished, EPIX channels un-swapped
Restore point before this change: `restore-code-2026-12-12-1606` / `restore-guide-2026-12-12-1606`
(Showcase fixed, IFC still a day late). The one before all of today's changes: `restore-code-2026-12-12-1536`.
Why (IFC): the 4:05 PM build fixed Showcase but not IFC ("one-day-late fixes: 2", both Showcase), because IFC's other
sources (directv/epgshare) also come out a day late, so the comparison saw nothing to fix.
What changed (build.py fix_day_late): for channels in DAY_LATE_CHANNELS, every source moves back 24 hours, with no
comparison. pick_source then takes the source covering furthest ahead, which is a fixed late source (a source that
was already right ends a day early after the move and loses).
Why (EPIX): on screen Dec 12 3:41-3:54 PM CT, "USA EPIX Hits LHD" (14) and "USA Epix Hits UHD" (15) played Much Ado
About Nothing, which was on MGM+ Marquee; "USA EPIX2" (16) played Dinner for Schmucks, which was on MGM+ Hits (and on
"USA MGM+ HITS" 72, the control). The provider's own guide ids agree: Epix Hits UHD = mgmmarquee.us, EPIX2 = mgmhits.us.
What changed (matching/match.py MANUAL): EPIX Hits LHD/UHD get MGM+ Marquee listings, EPIX2 gets MGM+ Hits listings.
Local matching test: only these EPIX/MGM+ entries change. Channels 72/73 (MGM+ HITS / MGM+ Marquee) now share
the guide entry with 16/15 through the provider ids; their listings stay the same. 1918 -> 1916 entries (two merged).
Expected: IFC, 14, 15 and 16 match what is on screen after the rebuild and TiviMate's next guide update.
Watch: if the provider fixes the EPIX streams, remove the two EPIX MANUAL lines and log it here.
To undo: `git revert` this commit on main, then run "Build TV guide" (or push restore-guide-2026-12-12-1606 to `guide`).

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
