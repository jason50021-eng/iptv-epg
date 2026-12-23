# IPTV guide: notes for Claude

Jason McGuire's custom TV guide (XMLTV) for the US channels on his xtremehd IPTV playlist, used in TiviMate
on Google TV (onn) boxes. Built nightly by GitHub Actions in this repo and published to the `guide` branch.

TiviMate guide URL: https://raw.githubusercontent.com/jason50021-eng/iptv-epg/guide/guide.xml.gz

## Talking to Jason
- He is not a developer. Plain language, short, direct. Tell him what changed and what (if anything) he does.
- Never use em dashes in anything you write to him.
- His routine action is "Update EPG" in TiviMate. Avoid asking him to touch GitHub unless unavoidable.
- Do not print or echo the provider login. It lives only in repository secrets.

## How it works
- `channels.py` reads the provider's live channel list (groups, names, numbers, guide IDs; no stream links)
  into `channels.json`. Needs secrets IPTV_SERVER, IPTV_USER, IPTV_PASS.
- `matching/match.py` matches every US channel to free listing sources from iptv-org/epg site channel lists
  (call signs for locals, names/aliases for cable). `matching/gen.py` writes `mapping.json`,
  `sources/{tvpassport,ontvtonight,other}.channels.xml`, `manual-fixes.txt`, `no-guide.txt`.
- The grab jobs run iptv-org/epg's grabber on each sources file (starting yesterday, Central time, 4 days).
- `build.py` turns the raw grabs into guide.xml.gz using mapping.json: picks the source that covers the
  furthest ahead, shifts West feeds +3h when only East listings exist, copies `<image>` to `<icon>` for
  artwork, drops shows that already ended, refuses to publish if under half the channels have data.
- `events.py` adds listings for game slot channels (NFL Sunday 705-717, NBA 01, ESPN+ 016, NHL, NCAAF/NCAAB,
  FloSports, DAZN, soccer, PPV...; groups in GAME_GROUPS) from the provider's current channel names. Every slot
  gets a listing (Up next / game / Ended / No event scheduled) and is also listed under its last 2 names
  (ids <slot>-prev1.ev). Runs hourly (games.yml) and in the nightly build (with --history prev-guide.xml.gz).
- `CHANGES.md` is the change log. Add an entry (what, expected result, how to undo) for every guide change.
- `report.py` writes `report.md`: channels that lost listings since last night, new channels with none.
- `publish.sh` force-pushes guide.xml.gz as the only file on the `guide` branch.

## Workflows (.github/workflows)
- guide.yml "Build TV guide": daily 08:23 UTC (2:23 AM Central). Jobs: match -> grab x3 -> publish.
  The match job keeps the previous mapping if matching fails or loses >10% of entries.
- games.yml "Update game listings": hourly, plus every 20 min Sundays 16:00-23:00 UTC.
- channels.yml "Save channel list": daily 07:41 UTC (also done inside the match job).

## TiviMate facts (verified Nov 5, 2026)
- In TiviMate, Jason's playlist uses ONLY this guide (the provider's own EPG source is unchecked).
- Matching: by the channel's provider guide ID if that ID exists in the guide, otherwise by exact name.
- Shared IDs: the provider gives some stations another station's ID (KYTV had WWLP's). Those IDs are not
  published (`matching/shared-ids.txt` = ALL), so those channels match by name. Confirmed working.
- Channel numbers in TiviMate = position within the group by provider order.

## Sources
- Work from GitHub: tvpassport.com (first choice, has descriptions/images), ontvtonight.com, epgshare01.online
  (whole-country files, downloaded once each by epgshare_grab.py: US2, US_LOCALS1, US_SPORTS1, FANDUEL1, PLEX1, DISTROTV1; grabbed one file per run because
  its grabber caches a single file. File names and channel IDs change, so the match job downloads the current
  epg_ripper_<TAG>.txt lists and EPGSHARE_TAGS in match.py names the files; iptv-org's epgshare lists are stale), directv.com, tvinsider.com, tvguide.com, i.mjh.nz (Pluto/Samsung/Roku/Plex/PBS),
  plex.tv, pluto.tv, xumo.tv, distro.tv.
- Do NOT use from GitHub: tvtv.us and streamingtvguides.com return nothing.
- tvpassport.com (Dec 13 2026 on): answers 429 "too many requests" to ~80-90% of requests from GitHub. Slowing it
  down (1 connection, 1 s delay) was tried Dec 20 and did not help, so it was undone. ~50 channels only tvpassport
  carries (NBC Seattle KING, WGN 9, UP TV, GAC Family, PBS Kids, Revolt, beIN Sports 3-8...) are blank meanwhile.
- events.py remembers the start it worked out for each game name in `<!-- ev-start ... -->` comments in the guide,
  so a finished Saturday game still named on a slot Sunday morning is not moved to Sunday.
- ontvtonight has two faults, both corrected (Dec 22 2026): its grabber dates pages that open with last evening's show a
  day late (grab-fixes/ontvtonight.py patches it before the grab), and its times are local but read as Eastern
  (build.py fix_ontvtonight_times compares with all other sites; hours saved in matching/ontvtonight-offsets.json).
  status.txt shows both; if "a day off" appears there, the grabber patch stopped working.
- report.md "Local stations at the wrong time" (audit.py) should be 0. If not, fix the cause, not single channels.
- Test a build without touching the live guide: run guide.yml with test=true; result and raw grabs go to `test-guide`.
- epgshare channel names come from their IDs; run-together names (MLB-SeattleMariners) are split in epgshare_name().
- Samsung TV Plus (i.mjh.nz) only publishes a few hours ahead, and some sources skip a day. build.py picks, per
  channel, the source covering the most hours from 3h ago to 3 days ahead (earlier sources win when within 15%).

## Self-check (selfcheck.py, gate.py, Dec 22 2026)
- report.md "Self-check": passed or HELD BACK, votes, voted-down channels, blanks filled, each website's record, source trouble.
- Held back = the publish job fails on purpose and the old guide stays. Find the cause first; do not loosen the limits to get it out.
- Outvoted channels are reported only while AUTO_SWITCH is False. After a week of good reports (from Dec 30 2026), show Jason
  the voted-down list and ask before turning it on.
- extra_grab.py must never print a URL (it holds the provider login). open-epg allows few downloads a day: do not rebuild often.
- Jason does not want repeat-airing notes, a worth-watching text, a game finder, or AI watching the streams.

## Fixing a channel
1. Find why it is blank: is it in `no-guide.txt` (no match) or matched but empty (check `status.txt`)?
2. Renamed network (e.g. EPIX -> MGM+): add to ALIAS in `matching/match.py`. Provider names that no source
   uses (e.g. "Detroit SportsNet" = "FanDuel Sports Network Detroit"): add to MANUAL in `matching/match.py`. Local station: check its call
   sign exists in a source (`calls_idx`). Provider-specific oddity: OVERRIDE_CALLS or norm() rules.
3. Test locally before pushing:
   - `git clone --depth 1 --filter=blob:none --sparse https://github.com/iptv-org/epg.git` then
     `git sparse-checkout set sites`
   - `curl -o channels.csv https://raw.githubusercontent.com/iptv-org/database/master/data/channels.csv`
   - `EPG_SITES=epg/sites IPTV_ORG_DB=channels.csv CHANNELS=channels.json MATCH_WORK=/tmp/w MATCH_OUT=/tmp/o python3 matching/match.py && ... python3 matching/gen.py`
   - Compare /tmp/o/mapping.json with the committed one: entry count should not drop.
4. Commit, push to main, run `gh workflow run guide.yml`, wait, then verify the published guide
   (channels with data should not drop vs the previous guide; check the channels you fixed have shows).

## Safety and rollback
- Backup branches: `backup-before-improvements` (code as of Nov 5 evening, known good) and `backup-guide`
  (a known-good guide.xml.gz). To restore the guide instantly: push backup-guide's commit to `guide`.
- Newest restore point (Jason approved as known good, Nov 7 2026 9:44 AM CT): `restore-code-2026-11-07-0944`
  and `restore-guide-2026-11-07-0944`. To roll back fully: reset main's code to restore-code (keep newer status
  commits out of it), push restore-guide's commit to `guide`, then rerun the build.
- Jason's rule: talk through planned guide changes and expected outcomes with him before making them in a
  live session. The Sunday weekly check still fixes automatically (he wants that) and reports after.
- To undo a bad code change: `git revert` the commit on main and rerun the build.
- Restore point Dec 22 2026: `restore-*-2026-12-22-1929` (before the whole-guide time fix).
- Restore point Dec 22 2026, known good: `restore-*-2026-12-22-2058` (before the self-checking guide).
- Restore points Dec 12 2026: `restore-*-2026-12-12-1536` (before all that day's changes) and `restore-*-2026-12-12-1606`
  (before the IFC finish and the EPIX swap).
- Restore point Dec 22 2026: `restore-*-2026-12-22-1912` (before the History West / History East UHD day-late fix).
- Known provider oddity (Dec 22 2026): "USA History West" streams the East feed, so its listings get no 3h shift.
- Known provider oddity (Dec 12 2026): "EPIX Hits LHD"/"Epix Hits UHD" stream MGM+ Marquee and "EPIX2" streams MGM+ Hits;
  MANUAL in match.py follows the streams. If the provider fixes them, remove those lines and log it.
- Never weaken the publish guard in build.py or the 10% guard in the match job.
- Known provider oddity (Nov 20 2026): "USA Paramount West" streams Showtime West, so MANUAL in match.py gives it Showtime
  West listings. Sunday check: compare what that channel plays (via Jason's reports) or whether its provider name/ID changed;
  if the provider fixes it, remove that MANUAL line and log it in CHANGES.md.
- Things that are expected to have no guide: Starzplay/ViX/TUDN/Conmebol numbered slots, Music Choice video,
  small public-access channels. Don't spend time on these.

## If the provider's server address or login changes
Jason updates the repository secrets (Settings > Secrets and variables > Actions): IPTV_SERVER, IPTV_USER,
IPTV_PASS. The guide URL in TiviMate does not change.
