#!/usr/bin/env python3
"""Build guide.xml.gz for the IPTV playlist.

Reads the raw guides grabbed from the free sources (channel ids S0001...), and writes one XMLTV
file whose channel ids / display names match the IPTV provider's channels, using mapping.json:
  id     - guide id TiviMate matches on (provider tvg-id, or our own id for channels without one)
  name   - exact channel name in the playlist (TiviMate matches on this when the id is missing)
  src    - source keys in priority order; the first one that returned programmes is used
  shift  - minutes to shift (West feeds built from an East schedule)

Usage: build.py OUTPUT.xml.gz RAW1.xml [RAW2.xml ...]
"""
import sys, json, gzip, os, re, datetime, collections, copy
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr
import selfcheck as S

HERE = os.path.dirname(os.path.abspath(__file__))
FMT = '%Y%m%d%H%M%S'


def shift_time(value, minutes):
    stamp, _, tz = value.partition(' ')
    t = datetime.datetime.strptime(stamp[:14], FMT) + datetime.timedelta(minutes=minutes)
    return t.strftime(FMT) + (' ' + tz if tz else '')


def add_artwork(el):
    """TiviMate shows a show's picture from <icon src>; the sources give it as <image>url</image>."""
    if el.find('icon') is None:
        img = (el.findtext('image') or '').strip()
        if img.startswith('http'):
            icon = ET.Element('icon', src=img)
            after = ('url', 'country', 'episode-num', 'video', 'audio', 'previously-shown', 'premiere',
                     'last-chance', 'new', 'subtitles', 'rating', 'star-rating', 'review', 'image')
            pos = next((i for i, c in enumerate(el) if c.tag in after), len(el))  # XMLTV element order
            el.insert(pos, icon)


def coverage_end(els):
    return max((e.get('stop') or e.get('start'))[:14] for e in els)


def pick_source(keys, progs):
    """Pick the source with the best coverage from 3 hours ago to 3 days ahead, preferring earlier
    (higher quality) sources when they are close. A source that skips today or only publishes a few
    hours ahead (Samsung TV Plus) loses to a backup that covers the whole window."""
    have = [k for k in keys if progs.get(k)]
    if not have:
        return None
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    lo, hi = now - datetime.timedelta(hours=3), now + datetime.timedelta(days=3)

    def hours(k):
        total = 0.0
        for e in progs[k]:
            try:
                a = datetime.datetime.strptime(e.get('start')[:14], FMT)
                b = datetime.datetime.strptime((e.get('stop') or e.get('start'))[:14], FMT)
            except (TypeError, ValueError):
                continue
            a, b = max(a, lo), min(b, hi)
            if b > a:
                total += (b - a).total_seconds() / 3600
        return total

    cover = {k: hours(k) for k in have}
    best = max(cover.values())
    return next(k for k in have if cover[k] >= best * 0.85 - 1)


def load_programmes(paths):
    progs = collections.defaultdict(list)
    for p in paths:
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            print(f'skip missing {p}')
            continue
        opener = gzip.open if p.endswith('.gz') else open
        try:
            with opener(p, 'rb') as f:
                for _, el in ET.iterparse(f, events=('end',)):
                    if el.tag == 'programme':
                        ch = el.get('channel')
                        if el.find('title') is not None:
                            progs[ch].append(el)
                    elif el.tag == 'channel':
                        el.clear()
        except ET.ParseError as e:  # a broken source file must not kill the whole guide
            print(f'parse error in {p}: {e}')
    for ch in progs:
        progs[ch].sort(key=lambda e: e.get('start'))
    return progs


REFERENCES = ('tvpassport.com', 'epgshare01.online', 'directv.com', 'tvinsider.com', 'tvguide.com')  # right times
OFFSETS = os.path.join(HERE, 'matching', 'ontvtonight-offsets.json')
# Channels whose stream does not follow their name: no West shift (Jason compared the screens, Dec 22 2026)
EAST_STREAMS = {'history-west.jm'}  # "USA History West" plays the East feed


def when(value):
    t = datetime.datetime.strptime(value[:14], FMT)
    z = value[15:]
    return t - datetime.timedelta(hours=int(z[:3]), minutes=int(z[0] + z[3:5])) if len(z) == 5 else t


def slots(els):
    """(short title, UTC start) of every show, so listings from different sites can be compared."""
    clean = lambda t: re.sub(r'^(live|new)', '', re.sub(r'\s*\(\d{4}\)|\W+', '', (t or '').lower()))[:16]
    return {(clean(e.findtext('title')), when(e.get('start'))) for e in els}


def matches(a, b, h):
    """How many of a's shows, moved h hours, are in b; and how many of them fall in the time b covers."""
    lo, hi = min(t for _, t in b), max(t for _, t in b)
    moved = [(n, t + datetime.timedelta(hours=h)) for n, t in a]
    moved = [x for x in moved if lo <= x[1] <= hi]
    return sum(x in b for x in moved), len(moved)


def fix_ontvtonight_times(mapping, progs, index):
    """ontvtonight lists each station in its local time but the grabber reads every time as Eastern, so a Central
    station comes out 1 hour early and a Pacific one 3 hours. Each station is compared with every other site that
    has it (not just tvpassport, which has blocked us since Dec 13 2026) to find its hours. Stations no other site
    can confirm tonight use the hours saved from an earlier build; West cable feeds without either get +3h.
    Also a safety net: a station whose listings are clearly one day off (grab-fixes/ontvtonight.py stopped working)
    is moved back a day."""
    saved = json.load(open(OFFSETS)) if os.path.exists(OFFSETS) else {}
    cache, hours, days, how = {}, {}, {}, collections.Counter()
    get = lambda k: cache.setdefault(k, slots(progs[k]))
    for m in mapping:
        for k in m['src']:
            site, site_id, name = index.get(k) or ('', '', '')
            if site != 'ontvtonight.com' or k in hours or not progs.get(k):
                continue
            best = None
            for r in m['src']:
                if (index.get(r) or [''])[0] not in REFERENCES or not progs.get(r):
                    continue
                n = {h: matches(get(k), get(r), h)[0] for h in range(-1, 7)}  # Atlantic -1 ... Hawaii +5/+6
                top = sorted(n.values(), reverse=True)
                h = max(n, key=lambda x: (n[x], -abs(x)))
                if top[0] >= 5 and top[0] >= 1.2 * top[1] and (best is None or top[0] > best[1]):
                    best = (h, top[0], r)
                # one day off?
                for x in n:
                    for d in (-24, 24):
                        hit, of = matches(get(k), get(r), x + d)
                        ref_hit, ref_of = matches(get(k), get(r), h)
                        if hit >= 12 and of and ref_of and hit / of > ref_hit / ref_of + .25 \
                                and (k not in days or hit > days[k][1]):
                            days[k] = (x + d, hit)
            if k in days:
                hours[k] = days[k][0]
                how['a day off'] += 1
            elif best:
                hours[k] = best[0]
                saved[site_id] = best[0]
                how['checked'] += 1
            elif site_id in saved:
                hours[k] = saved[site_id]
                how['saved'] += 1
            else:
                hours[k] = 3 if re.search(r'\b(west|pacific)\b', name, re.I) else 0
                how['west' if hours[k] else 'not confirmed'] += 1
            if m['id'] in EAST_STREAMS:
                hours[k] = 0
    for k, h in hours.items():
        if h:
            for e in progs[k]:
                e.set('start', shift_time(e.get('start'), h * 60))
                if e.get('stop'):
                    e.set('stop', shift_time(e.get('stop'), h * 60))
    with open(OFFSETS, 'w') as f:
        json.dump(dict(sorted(saved.items())), f, indent=0)
    return hours, how


# Listings of another station under the right name: tvpassport's "USA Network" entry is KMPT, a Korean pop channel
BAD_SOURCES = ('KMPT-TV6',)


def drop_wrong_sources(mapping, progs, index):
    """Forget a source whose shows match none of the channel's other sources when at least two of those agree with
    each other (it carries another station's listings), and the known BAD_SOURCES. Returns what was dropped."""
    dropped, cache = [], {}
    get = lambda k: cache.setdefault(k, slots(progs[k]))

    def agree(a, b):
        best = 0
        for h in range(-1, 7):
            hit, of = matches(get(a), get(b), h)
            if of >= 8:
                best = max(best, hit / of)
        ta, tb = {n for n, _ in get(a)}, {n for n, _ in get(b)}
        return max(best, len(ta & tb) / max(1, min(len(ta), len(tb))))

    for m in mapping:
        bad = {k for k in m['src'] if any(b in (index.get(k) or ['', '', ''])[2] for b in BAD_SOURCES)}
        ks = [k for k in m['src'] if k not in bad and progs.get(k) and len(get(k)) >= 10 and len({n for n, _ in get(k)}) >= 5]
        if len(ks) >= 3:
            a = {(x, y): agree(x, y) for i, x in enumerate(ks) for y in ks[i + 1:]}
            score = lambda k: max(v for p, v in a.items() if k in p)
            odd = {k for k in ks if score(k) < .2}
            if len(ks) - len(odd) >= 2:
                bad |= odd
        if bad:
            m['src'] = [k for k in m['src'] if k not in bad]
            dropped.append(f"{m['name']} ({', '.join(sorted((index.get(k) or ['?'])[0] for k in bad))})")
    return dropped


def main(out, raws):
    mapping = json.load(open(os.path.join(HERE, 'mapping.json'), encoding='utf-8'))
    progs = load_programmes(raws)
    idx_path = os.path.join(HERE, 'sources', 'index.json')
    index = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else {}
    dropped = drop_wrong_sources(mapping, progs, index)
    print(f'sources with another station\'s listings, not used: {len(dropped)} ({"; ".join(dropped) or "none"})')
    hours, how = fix_ontvtonight_times(mapping, progs, index)
    print(f'ontvtonight time fixes: {sum(1 for h in hours.values() if h)} of {len(hours)} stations moved ('
          + ', '.join(f'{h:+d}h x{list(hours.values()).count(h)}' for h in sorted(set(hours.values()))) + '); '
          + ', '.join(f'{k}: {n}' for k, n in how.items()))
    cutoff = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=3)
    check, log = {}, []
    folder = os.path.dirname(os.path.abspath(raws[0])) if raws else '.'

    # 1. choose the listings of each channel (West feeds built from an East schedule move by m['shift'])
    def moved(k, shift):
        out_ = []
        for el in progs[k]:
            el = copy.deepcopy(el)
            if shift:
                el.set('start', shift_time(el.get('start'), shift))
                if el.get('stop'):
                    el.set('stop', shift_time(el.get('stop'), shift))
            out_.append(el)
        return out_

    chosen, site_of, blank = {}, {}, []
    for m in mapping:
        src = pick_source(m['src'], progs)
        if src:
            chosen[m['id']], site_of[m['id']] = moved(src, m.get('shift') or 0), index.get(src, ['?'])[0]
        else:
            blank.append(m)
    # tvpassport only gets asked for channels nothing else covers (matching/gen.py reads this list)
    need = sorted(m['id'] for m in mapping if not any(progs.get(k) for k in m['src'] if (index.get(k) or [''])[0] != 'tvpassport.com'))
    json.dump(need, open(os.path.join(HERE, 'matching', 'need-tvpassport.json'), 'w'), indent=0)
    per_site = collections.Counter(s for m in mapping for s in {index[k][0] for k in m['src'] if progs.get(k) and k in index})

    # 2. every website votes on the listings we chose
    extras, notes = S.load_extras(folder, load_programmes, {i: S.slots(p) for i, p in chosen.items()})
    per_site.update({'extra:' + s: 0 for s in ('epgpw', 'openepg', 'provider')})
    for x in extras.values():
        per_site.update('extra:' + s for s in x)
    ballot = {}
    for m in mapping:
        if m['id'] not in chosen:
            continue
        sh = datetime.timedelta(minutes=m.get('shift') or 0)
        others = {index[k][0]: {(t, a + sh) for t, a in slots(progs[k])} for k in m['src']
                  if progs.get(k) and index.get(k, ['?'])[0] != site_of[m['id']]}
        others.update({s: S.slots(p) for s, p in extras.get(m['id'], {}).items()})
        ballot[m['id']] = dict(name=m['name'], site=site_of[m['id']], chosen=S.slots(chosen[m['id']]), others=others)
    count, against, record = S.votes(ballot)
    by_id = {m['id']: m for m in mapping}
    if S.AUTO_SWITCH:
        for i, name, old, pair in against:
            if pair:
                better = next((k for k in by_id[i]['src'] if index.get(k, ['?'])[0] in pair and progs.get(k)), None)
                chosen[i] = moved(better, by_id[i].get('shift') or 0) if better else extras[i][pair[0]]
                site_of[i] = index[better][0] if better else pair[0]

    # 3. blanks: extra guides, last good guide, East feed, network schedule
    prev = collections.defaultdict(list)
    prev_path = os.path.join(HERE, 'prev-guide.xml.gz')
    if os.path.exists(prev_path):
        prev = load_programmes([prev_path])
    entries = list(mapping)
    for k in extras:                       # channels that had no guide entry at all
        if k.startswith('name:'):
            base, n = re.sub(r'[^a-z0-9]+', '-', re.sub(r'^USA\s+', '', k[5:]).lower()).strip('-'), 1
            while (i := base + ('.jm' if n == 1 else f'-{n}.jm')) in by_id:
                n += 1
            m = dict(id=i, name=k[5:], shift=0, src=[], new=k)
            by_id[i] = m
            entries.append(m)
            blank.append(m)
    filled, live = collections.defaultdict(list), lambda ps: [e for e in ps if e.get('stop') and when(e.get('stop')) > cutoff]
    east = collections.defaultdict(list)
    for m in mapping:
        if m['id'] in chosen and not re.search(r'\bwest\b', m['name'], re.I) and not S.network(m['name']):
            east[S.brand(m['name'])].append(m['id'])
    offsets = json.load(open(OFFSETS))
    zone = {m['id']: S.zone(m['name'], offsets, [index[k][1] for k in m['src'] if k in index]) for m in entries}
    def span(ps):
        """(start, stop, programme), without the doubled entries some sites give; the longer one is kept."""
        best = {}
        for e in ps:
            a, b, k = when(e.get('start')), when(e.get('stop') or e.get('start')), S.key(e.findtext('title'))
            if (a, k) not in best or b > best[a, k][1]:
                best[a, k] = (a, b, e)
        rows = sorted(best.values(), key=lambda x: x[0])
        # a doubled entry can carry a stop time that runs into the next show
        return [(a, min(b, rows[n + 1][0]) if n + 1 < len(rows) and rows[n + 1][0] > a else b, e) for n, (a, b, e) in enumerate(rows)]

    plans = S.master([(S.network(m['name']), zone[m['id']], span(chosen[m['id']])) for m in mapping
                      if m['id'] in chosen and S.network(m['name']) and zone[m['id']] is not None])
    for m in list(blank):
        i, got, how = m['id'], None, None
        ex = extras.get(m.get('new') or i, {})
        for s in ('epgpw', 'openepg', 'provider'):
            if len(live(ex.get(s, []))) >= 3:
                got, how = [copy.deepcopy(e) for e in ex[s]], s
                break
        if not got and len(live(prev.get(i, []))) >= 3 and not i.endswith('.ev'):
            got, how = live(prev[i]), "last night's guide"
        if not got and re.search(r'\bwest\b', m['name'], re.I) and east.get(S.brand(m['name'])):
            got = [copy.deepcopy(e) for e in chosen[east[S.brand(m['name'])][0]]]
            for e in got:
                e.set('start', shift_time(e.get('start'), 180))
                e.set('stop', shift_time(e.get('stop') or e.get('start'), 180))
            how = 'East feed +3h'
        plan = plans.get((S.network(m['name']), zone[i]))
        if not got and plan:
            got = []
            now = cutoff + datetime.timedelta(hours=3)
            for a, b, e in S.from_master(plan, cutoff, now + datetime.timedelta(days=2)):
                e = copy.deepcopy(e) if e is not None else ET.fromstring('<programme><title lang="en">Local programming</title></programme>')
                e.set('start', S.stamp(a))
                e.set('stop', S.stamp(b))
                got.append(e)
            how = 'network schedule'
        if got:
            chosen[i], site_of[i] = got, how
            filled[how].append(m['name'])
            blank.remove(m)

    # 4. tripwires on the finished listings
    info = {m['id']: (m['name'], S.network(m['name']), zone[m['id']],
                      [x for x in span(chosen[m['id']]) if x[1] > cutoff]) for m in entries if m['id'] in chosen}
    tripped = S.tripwires([v for v in info.values() if v[1]])

    # 5. "If this freezes" line
    twins = collections.defaultdict(list)
    ch_path = os.path.join(HERE, 'channels.json')
    if os.path.exists(ch_path):
        for c in json.load(open(ch_path, encoding='utf-8'))['channels']:
            if c.get('epg_id') in by_id and c['name'] != by_id[c['epg_id']]['name'] and re.match(r'USA? |[A-Z]{2} \|', c['name']):
                twins[c['epg_id']].append(c['name'])
    with_line, total = S.freeze(info, twins)

    # 6. write it
    used, n_prog = 0, 0
    tmp = out + '.tmp'
    with gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=9) as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="iptv-epg">\n')
        for m in entries:
            if m['id'] in chosen:
                f.write(f'  <channel id={quoteattr(m["id"])}><display-name>{escape(m["name"])}</display-name></channel>\n')
        for m in entries:
            if m['id'] not in chosen:
                continue
            used += 1
            for a, b, el in info[m['id']][3]:
                el.set('stop', S.stamp(b))
                el.set('start', S.stamp(a))
                el.set('channel', m['id'])
                add_artwork(el)
                el.tail = None
                f.write('  ' + re.sub(r'>\s*\n\s*<', '><', ET.tostring(el, encoding='unicode')).replace('\n', '&#10;') + '\n')
                n_prog += 1
        f.write('</tv>\n')
    os.replace(tmp, out)

    print('extra guides: ' + '; '.join(notes or ['none']))
    print('votes: ' + ', '.join(f'{k}: {n}' for k, n in count.most_common()))
    print('blanks filled: ' + (', '.join(f'{k}: {len(v)}' for k, v in filled.items()) or 'none'))
    print(f'"If this freezes" line: {with_line} of {total} programmes')
    print(f'tripwires: {len(tripped)} stations')
    print(f'guide channels with data: {used}/{len(entries)}, programmes: {n_prog}')
    empty = [m['name'] for m in blank]
    print(f'no data today ({len(empty)}): ' + '; '.join(empty[:60]) + (' ...' if len(empty) > 60 else ''))
    check = dict(votes=dict(count), voted_down=[dict(name=n, site=s, better=list(p)) for _, n, s, p in against if p],
                 disputed=[f'{n} ({s})' for _, n, s, p in against if not p],
                 record={k: v for k, v in sorted(record.items())}, filled=dict(filled), tripped=tripped,
                 sources=dict(per_site), notes=notes, blank=empty)
    json.dump(check, open(os.path.join(HERE, 'check.json'), 'w', encoding='utf-8'), indent=1)
    if used < len(entries) * 0.5:
        sys.exit('fewer than half the channels have data; refusing to publish')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
