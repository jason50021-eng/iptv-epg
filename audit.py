#!/usr/bin/env python3
"""Daily check: do the ABC/NBC/CBS/FOX stations show their network's evening shows at a possible time?
Usage: audit.py GUIDE.xml.gz REPORT.md     appends the result to the report.

The network's evening is what most of its stations show (by clock time). A station may be 0 to 5 hours behind it
(Eastern/Central 0, Mountain +1, Pacific +3, Alaska +4, Hawaii +5). Anything else, such as a day late (+23/+24)
or an hour early (-1), means the station's listings have wrong times."""
import collections, datetime, gzip, json, os, re, sys
import xml.etree.ElementTree as ET
from build import when, HERE

NETS = ('ABC', 'NBC', 'CBS', 'FOX')


def audit(guide):
    names = {m['id']: m['name'] for m in json.load(open(os.path.join(HERE, 'mapping.json'), encoding='utf-8'))}
    net = {}
    for i, n in names.items():
        found = [x for x in NETS if re.search(rf'\b{x} ?\d*\b', n, re.I)]
        if len(found) == 1 and re.search(r'\b[KW][A-Z]{2,3}\b', n) and not re.search(r'-?D(T)?\d', n):
            net[i] = found[0]
    shows, now = collections.defaultdict(set), datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    with gzip.open(guide, 'rb') as f:
        for _, el in ET.iterparse(f, events=('end',)):
            if el.tag == 'programme' and el.get('channel') in net:
                t = when(el.get('start'))
                title = re.sub(r'\W+', '', re.sub(r'\bnew$|^live', '', (el.findtext('title') or '').lower().strip()))[:14]
                shows[el.get('channel')].add((title, t))
            if el.tag == 'programme':
                el.clear()
    bad, ok, unsure = [], 0, []
    for x in NETS:
        ids = [i for i in net if net[i] == x and shows.get(i)]
        votes = collections.Counter(s for i in ids for s in shows[i] if s[1].hour in (0, 1, 2, 3))  # 7-11 PM Eastern
        prime = {s for s, n in votes.items() if n >= .3 * len(ids)}
        for i in ids:
            n = {h: len({(a, t - datetime.timedelta(hours=h)) for a, t in shows[i]} & prime) for h in range(-26, 27)}
            h = max(n, key=lambda y: (n[y], -abs(y)))
            if n[h] < 3:
                unsure.append(names[i])
            elif 0 <= h <= 5 or n[h] < 1.3 * max(n[y] for y in range(0, 6)):
                ok += 1
            else:
                bad.append(f'{names[i]} ({h:+d}h)')
    return ok, bad, unsure


if __name__ == '__main__':
    ok, bad, unsure = audit(sys.argv[1])
    lines = ['', f'## Local stations at the wrong time ({len(bad)})', '',
             f'{ok} ABC/NBC/CBS/FOX stations match their network; {len(unsure)} could not be checked.', '']
    lines += [f'- {b}' for b in bad] or ['- none']
    lines += ['', 'Could not be checked: ' + ('; '.join(unsure) or 'none'), '']
    print('\n'.join(lines))
    if len(sys.argv) > 2:
        open(sys.argv[2], 'a', encoding='utf-8').write('\n'.join(lines))
