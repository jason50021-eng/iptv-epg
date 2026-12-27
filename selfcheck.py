#!/usr/bin/env python3
"""The guide checks itself before it is published (added Dec 22 2026). Used by build.py.

votes()       every website that carries a channel gets one vote on whether the chosen listings are right
fill_blanks() channels nothing else covers: extra guides, last night's guide, the East feed, the network's schedule
master()      each network's evening schedule, worked out from all of its stations
tripwires()   shows that can only air on certain days or hours (Monday Night Football on a Tuesday = broken)
freeze()      "If this freezes: ..." line with other channels showing the same thing at the same time
gate()        too many wrong stations = do not publish, the last good guide stays up
"""
import collections, datetime, json, os, re
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
UTC, NY = datetime.timezone.utc, ZoneInfo('America/New_York')
H = datetime.timedelta(hours=1)
FMT = '%Y%m%d%H%M%S'
# False: a losing vote is reported, not acted on. Turn on after a week of good reports (first week of Jan 2027).
AUTO_SWITCH = False
NETS = ('ABC', 'NBC', 'CBS', 'FOX')
CALL = re.compile(r'\b([KW][A-Z]{2,3})\b')
NOT_CALLS = {'WEST', 'WILD', 'KIDS', 'WAR', 'WTF', 'WWE', 'WOW'}
ZONES = {**dict.fromkeys('AL AR IL IA KS LA LO MN MS MO NE ND OK SD TN TX WI'.split(), 1),
         **dict.fromkeys('AZ CO ID MT NM UT WY'.split(), 2), **dict.fromkeys('CA NV OR WA'.split(), 3), 'AK': 4, 'HI': 5}


def when(v):
    t = datetime.datetime.strptime(v[:14], FMT)
    z = v[15:]
    return t - datetime.timedelta(hours=int(z[:3]), minutes=int(z[0] + z[3:5])) if len(z) == 5 else t


def stamp(t):
    return t.strftime(FMT) + ' +0000'


def key(t):
    return re.sub(r'^(live|new)', '', re.sub(r'\s*\(\d{4}\)|\W+', '', re.sub(r'\s*\bnew$', '', (t or '').lower().strip())))[:16]


def slots(els):
    return {(key(e.findtext('title')), when(e.get('start'))) for e in els}


def agree(a, b, h=0):
    """(share of a's shows that b has at the same time, how many could be compared)"""
    if not a or not b:
        return 0, 0
    lo, hi = min(t for _, t in b), max(t for _, t in b)
    m = [(n, t + h * H) for n, t in a if lo <= t + h * H <= hi]
    return (sum(x in b for x in m) / len(m) if m else 0), len(m)


def network(name):
    f = [n for n in NETS if re.search(rf'\b{n} ?\d*\b', name, re.I)]
    c = [x for x in CALL.findall(name) if x not in NOT_CALLS]
    return f[0] if len(f) == 1 and c and 'NETWORK' not in name.upper() else None


# ---------- extra guides ----------
def load_extras(folder, load, chosen):
    """{entry id or channel name: {site: [programmes]}}, times corrected. epg.pw's times are 8 hours late (Dec 2026),
    so each site's clock is worked out from the channels it shares with us and must be the same for nearly all."""
    path = os.path.join(folder, 'extra-index.json')
    if not os.path.exists(path):
        return {}, []
    index = json.load(open(path, encoding='utf-8'))
    out, notes = collections.defaultdict(dict), []
    for site in ('epgpw', 'openepg', 'provider'):
        progs = load([os.path.join(folder, f'raw-extra-{site}.xml')])
        ks = [k for k, x in index.items() if x['site'] == site and progs.get(k)]
        if not ks:
            notes.append(f'{site}: no data tonight')
            continue
        clock = collections.Counter()
        for k in ks:
            e = next((o[0] for o in index[k]['ours'] if o[0] in chosen), None)
            if not e:
                continue
            a = slots(progs[k])
            r = {h: agree(a, chosen[e], h) for h in range(-14, 15)}
            r = {h: v for h, v in r.items() if v[1] >= 8 and v[0] >= .6}
            if r:
                clock[max(r, key=lambda h: (r[h][0], -abs(h)))] += 1
        total = sum(clock.values())
        h, n = clock.most_common(1)[0] if clock else (0, 0)
        if total < 100 or n < .8 * total:
            notes.append(f'{site}: not used, its times could not be confirmed ({dict(clock.most_common(3))})')
            continue
        for k in ks:
            if h:
                for e in progs[k]:
                    for f in ('start', 'stop'):
                        if e.get(f):
                            e.set(f, stamp(when(e.get(f)) + h * H))
            for entry, name, _ in index[k]['ours']:
                out[entry or 'name:' + name].setdefault(site, progs[k])
        notes.append(f'{site}: {len(ks)} channels, clock {h:+d}h, agrees with {n} of {total}')
    return out, notes


# ---------- votes ----------
def votes(entries):
    """entries: {id: dict(name, site, chosen=slots, others={site: slots})}. One vote per website.
    Returns counts, channels the vote goes against [(name, chosen site, better site)], and each site's record."""
    count, against = collections.Counter(), []
    record = collections.defaultdict(lambda: [0, 0])
    for i, x in entries.items():
        yes, no = [], []
        for site, s in x['others'].items():
            r, n = agree(x['chosen'], s)
            r2, n2 = agree(s, x['chosen'])
            if min(n, n2) < 6:
                continue
            r = max(r, r2)
            (yes if r >= .45 else no if r < .2 else []).append(site)
        if not yes and not no:
            count['only one source'] += 1
            continue
        for s in yes:
            record[s][0] += 1
        for s in no:
            record[s][1] += 1
        record[x['site']][0 if len(yes) >= len(no) else 1] += 1
        if yes and not no:
            count['confirmed'] += 1
        elif len(yes) >= len(no):
            count['confirmed, one site differs'] += 1
        else:
            # do the others agree with each other? then the chosen one is wrong
            pair = next(((a, b) for a in no for b in no if a < b and agree(x['others'][a], x['others'][b])[0] >= .45), None)
            if pair:
                count['voted down'] += 1
                against.append((i, x['name'], x['site'], pair))
            else:
                count['disputed'] += 1
                against.append((i, x['name'], x['site'], None))
    return count, against, record


# ---------- network master schedule ----------
def zone(name, offsets, src_ids):
    m = re.match(r'^([A-Z]{2}) ?\|', name)
    for s in src_ids:
        if s in offsets and 0 <= offsets[s] <= 5:
            return offsets[s]
    if m:
        if m.group(1) == 'AL' and re.search('fairbanks|anchorage|juneau', name, re.I):  # the provider writes AL for Alaska
            return 4
        return ZONES.get(m.group(1), 0)
    return None


def master(stations):
    """stations: [(network, zone, [(start, stop, element)])] -> {(network, zone): {half hour: element}}"""
    groups = collections.defaultdict(list)
    for n, z, p in stations:
        groups[n, z].append(p)
    out = {}
    for g, lists in groups.items():
        if len(lists) < 5:
            continue
        cells = collections.defaultdict(lambda: collections.defaultdict(list))
        for p in lists:
            for a, b, e in p:
                t = a.replace(minute=0 if a.minute < 30 else 30, second=0)
                if t < a:
                    t += datetime.timedelta(minutes=30)
                if b <= t:          # short show inside a half hour
                    t -= datetime.timedelta(minutes=30)
                while t < b:
                    cells[t][key(e.findtext('title'))].append((a, b, e))
                    t += datetime.timedelta(minutes=30)
        plan = {}
        for t, by in cells.items():
            k, v = max(by.items(), key=lambda kv: len(kv[1]))
            if k and len(v) >= .6 * len(lists):
                plan[t] = v[0]
        out[g] = plan
    return out


def from_master(plan, lo, hi):
    """Listings for a blank station: the network's shows, "Local programming" in between."""
    out, t = [], lo.replace(minute=0, second=0)
    half = datetime.timedelta(minutes=30)
    while t < hi:
        hit = plan.get(t)
        if hit:
            a, b, e = hit
            a = max(a, out[-1][1]) if out else a
            if b > a:
                out.append((a, b, e))
            t = max(b.replace(minute=0 if b.minute < 30 else 30, second=0), t + half)
        else:
            if out and out[-1][2] is None:
                out[-1] = (out[-1][0], t + half, None)
            else:
                out.append((max(t, out[-1][1]) if out else t, t + half, None))
            t += half
    return [x for x in out if x[1] > x[0]]


# ---------- tripwires ----------
# network, title, allowed local weekdays (0 = Monday), allowed local start hours (24 = midnight of that evening)
WD, ALL = (0, 1, 2, 3, 4), (0, 1, 2, 3, 4, 5, 6)
RULES = [
    ('ABC', r'^monday night (football|kickoff)', (0,), None),
    ('NBC', r'^(nbc )?sunday night football|^football night in america', (6,), None),
    ('ABC', r'^good morning america$', WD, (6, 7, 8)),
    ('ABC', r'^good morning america$', (5, 6), (5, 6, 7, 8, 9, 10, 11)),   # weekend edition, often titled the same
    ('ABC', r'^the view$', WD, (9, 10, 11, 12)),
    ('ABC', r'^jimmy kimmel live', WD, (22, 23, 24)),
    ('ABC', r'^this week with george', (6,), (5, 6, 7, 8, 9, 10, 11)),
    ('ABC', r'^abc world news tonight', ALL, (15, 16, 17, 18, 19, 1, 2, 3, 4)),
    ('NBC', r'^the tonight show', WD, (22, 23, 24, 25, 26)),
    ('NBC', r'^nbc nightly news', ALL, (15, 16, 17, 18, 19, 1, 2, 3, 4)),
    ('NBC', r'^meet the press', (6,), (5, 6, 7, 8, 9, 10, 11)),
    ('NBC', r'^late night with seth', WD, (23, 24, 25, 26, 27)),
    ('CBS', r'^cbs mornings$', WD, (6, 7, 8, 9)),
    ('CBS', r'^cbs evening news', ALL, (15, 16, 17, 18, 19, 1, 2, 3, 4)),
    ('CBS', r'^the price is right$', WD, (9, 10, 11)),
    ('CBS', r'^60 minutes$', (6,), (18, 19, 20, 21)),
    ('CBS', r'^face the nation', (6,), (5, 6, 7, 8, 9, 10, 11)),
]
RULES = [(n, re.compile(t, re.I), d, h) for n, t, d, h in RULES]


def tripwires(stations):
    """stations: [(name, network, zone, [(start, stop, element)])] -> {name: ["Monday Night Football on Tue 6 PM", ...]}"""
    out = {}
    for name, net, z, progs in stations:
        hits, seen = [], 0
        for a, b, e in progs:
            if e is None:
                continue
            t = re.sub(r'\s+new$|^live:?\s*', '', (e.findtext('title') or '').strip(), flags=re.I)
            loc = a.replace(tzinfo=UTC).astimezone(NY).replace(tzinfo=None) - (z or 0) * H
            fits = []   # one entry per rule for this show; fine when any of its rules allows the slot
            for n, rx, days, hours in RULES:
                if n != net or not rx.search(t):
                    continue
                day, hr = loc.weekday(), loc.hour
                if hours and hr < 4 and max(hours) >= 23:   # after midnight belongs to the evening before
                    day, hr = (day - 1) % 7, hr + 24
                fits.append(day in days and not (hours and z is not None and hr not in hours))
            if fits:
                seen += 1
                if not any(fits):
                    hits.append(f'{t} on {loc:%a} {loc.hour % 12 or 12} {"AM" if loc.hour < 12 else "PM"}')
        # one odd slot can be a real preemption or repeat; a broken station trips on most of its shows
        if hits and (len(hits) >= max(2, .4 * seen) or any(h.lower().startswith('monday night') for h in hits)):
            out[name] = hits
    return out


# ---------- "If this freezes" ----------
GENERIC = re.compile(r'^(paid prog|local prog|news|sign off|to be announced|tba|programming|no info|off air|infomercial|'
                     r'teleshopping|shop|movie$|sports$|show$|live$|various|music)', re.I)
HOME = 'KSPR KMIZ KYTV KOMU KOLR KRCG KRBK KQFX KMBC KSHB KCTV WDAF KSDK KMOV KTVI KDNL'.split()


def brand(n):
    n = re.sub(r'\(.*?\)|\*', ' ', re.sub(r'^USA?:?\s+', '', n))
    n = re.sub(r'\bgame show( network)?\b', 'gsn', n, flags=re.I)
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\b(east|west|uhd|lhd|fhd|hd|sd|4k|backup|channel|network|tv|the)\b', ' ', n.lower()))


def pretty(n):
    m = re.match(r'^[A-Z]{2} \| *([^|]*?) *\| *(.+)$', n)      # 'MO | Kansas City | NBC KSHB' -> 'NBC KSHB Kansas City'
    n = f'{m[2]} {m[1]}' if m else n
    n = re.sub(r'\s+', ' ', re.sub(r'^USA?:?\s+|\*', '', n)).strip()
    return n if len(n) <= 34 else n[:33].rstrip() + '…'


def tokens(e):
    out = set()
    text = (e.findtext('sub-title') or '') + ' | ' + (e.findtext('desc') or '')
    for x in e.findall('episode-num'):
        m = re.search(r'S(\d+)\s*E(\d+)', x.text or '', re.I)
        if m:
            out.add(f'{int(m[1])}x{int(m[2])}')
    m = re.search(r'Season (\d+),? Episode (\d+)', text)
    if m:
        out.add(f'{int(m[1])}x{int(m[2])}')
    for part in ((e.findtext('sub-title') or ''), re.split(r' - Season \d', e.findtext('desc') or '')[0]):
        p = re.sub(r'\W+', '', part.lower())[:22]
        if len(p) >= 4:
            out.add(p)
    return out


def freeze(channels, twins):
    """channels: {id: (name, network, zone, [(start, stop, element)])}; twins: {id: [other channel names on the same entry]}
    Adds the line to the description. Returns (programmes with a line, programmes)."""
    at = collections.defaultdict(list)
    for i, (name, net, z, progs) in channels.items():
        for a, b, e in progs:
            k = key(e.findtext('title')) if e is not None else ''
            if len(k) >= 3 and not GENERIC.search(e.findtext('title') or ''):
                at[a.replace(second=0), k].append((i, e, b))
    call = {i: next((c for c in CALL.findall(x[0]) if c not in NOT_CALLS), None) if x[1] else None for i, x in channels.items()}
    br = {i: brand(x[0]) for i, x in channels.items()}
    we = {i: bool(re.search(r'\b(west|pacific)\b', x[0], re.I)) for i, x in channels.items()}
    lines, total = {}, 0
    for (a, k), group in at.items():
        info = [(i, e, b, tokens(e)) for i, e, b in group] if len(group) > 1 else [(group[0][0], group[0][1], group[0][2], set())]
        for i, e, b, tk in info:
            total += 1
            name, net, z, _ = channels[i]
            found = []
            for j, e2, b2, tk2 in info:
                if j == i or abs((b2 - b).total_seconds()) > 1800:
                    continue
                same_station = (call[i] and call[i] == call[j] and net == channels[j][1]) or (br[i] and br[i] == br[j] and we[i] == we[j])
                same_net = net and net == channels[j][1]
                if not (same_station or tk & tk2):
                    continue
                if net and not (same_station or same_net):
                    continue
                home = HOME.index(call[j]) if call[j] in HOME else 99
                found.append((0 if same_station else 1 if not channels[j][1] else 2, home,
                              abs((channels[j][2] or 0) - (z or 0)), len(channels[j][0]), call[j] or '', channels[j][0]))
            names, had = [], {call[i]} if call[i] else set()
            for f in sorted(found):        # one feed per other station
                if f[-1] and (f[0] == 0 or not f[5] or f[5] not in had):
                    names.append(f[-1])
                    had.add(f[5])
            names = names[:3]
            names += [t for t in twins.get(i, []) if t not in names][:max(0, 3 - len(names))]
            uniq = list(dict.fromkeys(pretty(n) for n in names if pretty(n) != pretty(name)))[:3]
            if uniq:
                lines[id(e)] = (e, 'If this freezes: ' + ', '.join(uniq))
    for e, line in lines.values():
        d = e.find('desc')
        if d is None:
            d = ET.Element('desc', lang='en')
            pos = max((n for n, c in enumerate(e) if c.tag in ('title', 'sub-title')), default=-1) + 1
            e.insert(pos, d)
        text = re.sub(r'( • )?If this freezes: [^•]*( • |$)', '', d.text or '').strip()  # last night's line, if any
        # TiviMate shows only the first lines, so on long descriptions the backup goes first
        d.text = line if not text else f'{text} • {line}' if len(text) <= 150 else f'{line} • {text}'
    return len(lines), total


# ---------- publish or hold ----------
def gate(wrong, voted_down, last):
    """Reason not to publish, or None. last: numbers from the last guide that was published."""
    base = last.get('wrong', 0)
    if wrong > max(25, 2 * base + 15):
        return f'{wrong} local stations are at the wrong time (last good guide: {base})'
    base = last.get('voted_down', voted_down)
    if voted_down > max(60, 2 * base + 30):
        return f'{voted_down} channels were voted down by the other websites (last good guide: {base})'
    return None
