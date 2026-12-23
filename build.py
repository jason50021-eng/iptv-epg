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
import sys, json, gzip, os, re, datetime, collections
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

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
    clean = lambda t: re.sub(r'^(live|new)', '', re.sub(r'\(\d{4}\)|\W+', '', (t or '').lower()))[:16]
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
    used, empty, n_prog = 0, [], 0
    cutoff = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=3)).strftime(FMT)
    tmp = out + '.tmp'
    with gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=9) as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="iptv-epg">\n')
        chosen = []
        for m in mapping:
            src = pick_source(m['src'], progs)
            if not src:
                empty.append(m['name'])
                continue
            chosen.append((m, src))
            f.write(f'  <channel id={quoteattr(m["id"])}><display-name>{escape(m["name"])}</display-name></channel>\n')
        for m, src in chosen:
            used += 1
            for el in progs[src]:
                if (el.get('stop') or el.get('start'))[:14] < cutoff:
                    continue  # already over
                el.set('channel', m['id'])
                add_artwork(el)
                start, stop = el.get('start'), el.get('stop')
                if m.get('shift'):
                    el.set('start', shift_time(start, m['shift']))
                    if stop:
                        el.set('stop', shift_time(stop, m['shift']))
                el.tail = None
                f.write('  ' + re.sub(r'>\s*\n\s*<', '><', ET.tostring(el, encoding='unicode')).replace('\n', ' ') + '\n')
                el.set('start', start)
                if stop:
                    el.set('stop', stop)
                n_prog += 1
        f.write('</tv>\n')
    os.replace(tmp, out)
    print(f'guide channels with data: {used}/{len(mapping)}, programmes: {n_prog}')
    print(f'no data today ({len(empty)}): ' + '; '.join(empty[:60]) + (' ...' if len(empty) > 60 else ''))
    if used < len(mapping) * 0.5:
        sys.exit('fewer than half the channels have data; refusing to publish')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
