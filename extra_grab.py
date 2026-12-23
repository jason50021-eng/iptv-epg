#!/usr/bin/env python3
"""Extra guide files that are used as extra votes and to fill blanks (added Dec 22 2026).

Downloads three ready-made guides and keeps only the channels we have:
  provider   the IPTV provider's own guide (needs the IPTV_* secrets; no login details are written)
  epgpw      https://epg.pw/xmltv/epg_US.xml.gz
  openepg    https://www.open-epg.com/files/unitedstates.xml.gz (at most once a day, 2 days of listings)
Writes raw-extra-<name>.xml (channel ids X-<name>-1...) and extra-index.json: which of our channels each one is.
Usage: extra_grab.py CHANNELS.json MAPPING.json OUTPUT_DIR
"""
import collections, gzip, html, io, json, os, re, sys, tempfile, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

STOP = {'uhd', 'lhd', 'fhd', 'hd', 'sd', '4k', 'hdtv', '1080', '1080p', '720', '720p', 'backup', 'back', 'up', 'east', 'eastern',
        'west', 'pacific', 'feed', 'us', 'usa', 'hevc', 'raw', 'channel', 'network', 'tv', 'television', 'the', 'live', 'latin'}
NOT_CALLS = {'WEST', 'WILD', 'KIDS', 'WOW', 'WWE', 'WAR', 'KISS', 'WINE', 'WIND', 'KUNG', 'WIRE', 'WARS', 'WTF', 'KTV',
             'WORD', 'WGN'}
CALL = re.compile(r'\b([KW][A-Z]{2,3})(?:[- ]?(?:DT|TV|LD|CD|CA|LP|D)?-?(\d)?)\b')


def west(n):
    return bool(re.search(r'\b(west|pacific)\b', n, re.I))


def call(n):
    """('KTBS', 1) from 'USA ABC 3 KTBS SHREVEPORT', 'KTBS-DT', 'ABC (KTBS) ...'"""
    if n != n.upper() and not re.search(r'[(|]|\b(ABC|NBC|CBS|FOX|CW|PBS)\b|-(DT|TV|LD|CD)', n):
        return None
    for m in CALL.finditer(n):
        if m.group(1) not in NOT_CALLS:
            return m.group(1), int(m.group(2) or 1)
    return None


def norm(n):
    n = html.unescape(n).lower()
    n = n.replace('&', ' and ').replace('+', ' plus ').replace("'", '')
    n = re.sub(r'\(.*?\)|\.us\d*\b', ' ', n)
    words = [w for w in re.sub(r'[^a-z0-9]+', ' ', n).split() if w not in STOP]
    return ''.join(words)


def fetch(url, agent='iptv-epg/1.0'):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': agent})
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
            return gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data
        except Exception as e:
            code = getattr(e, 'code', '')
            print(f'  attempt {attempt + 1} failed: {type(e).__name__} {code}')  # never print the url: it can hold the login
            if code in (401, 403, 404, 429):
                return None
            time.sleep(20 * (attempt + 1))


def sources():
    if os.environ.get('IPTV_USER'):
        s = os.environ['IPTV_SERVER'].rstrip('/')
        s = s if s.startswith('http') else 'http://' + s
        q = urllib.parse.urlencode({'username': os.environ['IPTV_USER'], 'password': os.environ['IPTV_PASS']})
        yield 'provider', [f'{s}/xmltv.php?{q}'], 'TiviMate/5.1.6'
    yield 'epgpw', ['https://epg.pw/xmltv/epg_US.xml.gz'], 'iptv-epg/1.0'
    yield 'openepg', ['https://www.open-epg.com/files/unitedstates.xml.gz'], 'iptv-epg/1.0'


def main(channels, mapping, out):
    chans = json.load(open(channels, encoding='utf-8'))['channels']
    ours = json.load(open(mapping, encoding='utf-8'))
    pid = {c['name'].strip(): c.get('epg_id') for c in chans}
    share = collections.defaultdict(set)      # provider guide id -> the different channels that carry it
    for c in chans:
        if c.get('epg_id'):
            share[c['epg_id'].lower()].add(str(call(c['name']) or norm(c['name'])))
    # our guide entries, plus the channels no other source has (no-guide.txt), as (key, channel name, provider id)
    wanted = [(m['id'], m['name'], pid.get(m['name'])) for m in ours]
    ids = {m['id'] for m in ours}
    blank = os.path.join(os.path.dirname(os.path.abspath(mapping)), 'no-guide.txt')
    if os.path.exists(blank):
        for n in open(blank, encoding='utf-8').read().split('\n\n', 1)[-1].splitlines():
            if n.strip() and pid.get(n.strip()) not in ids:
                wanted.append((None, n.strip(), pid.get(n.strip())))
    index, summary = {}, {}
    for site, urls, agent in sources():
        n_ch = n_pr = 0
        keys = {}
        with open(os.path.join(out, f'raw-extra-{site}.xml'), 'w', encoding='utf-8') as f, \
                open(os.path.join(out, f'names-{site}.txt'), 'w', encoding='utf-8') as nf:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<tv>\n')
            for part, url in enumerate(urls):
                data = fetch(url, agent)
                if not data:
                    print(f'{site} part {part + 1}: no data')
                    continue
                data = re.sub(rb'[\x00-\x08\x0b\x0c\x0e-\x1f]', b'', data)
                here, byname, bycall, byid = {}, {}, {}, {}
                try:
                    it = ET.iterparse(io.BytesIO(data), events=('end',))
                    progs = 0
                    ready = False
                    held = []
                    for _, el in it:
                        if el.tag == 'channel':
                            cid = el.get('id') or ''
                            nms = [d.text or '' for d in el.findall('display-name')] or [cid]
                            nf.write(cid + '\t' + ' / '.join(nms) + '\n')
                            here[cid] = nms
                            for x in nms + [cid]:
                                k = call(x)
                                if k:
                                    bycall.setdefault((k, west(x)), cid)
                                if len(norm(x)) >= 2:
                                    byname.setdefault((norm(x), west(x)), cid)
                            byid[cid.lower()] = cid
                            el.clear()
                        elif el.tag == 'programme':
                            if not ready:
                                ready = True
                                pick = collections.defaultdict(list)
                                for e, n, i in wanted:
                                    k = call(n)
                                    cid = bycall.get((k, False)) if k else byname.get((norm(n), west(n))) if len(norm(n)) >= 2 else None
                                    how = 'name'
                                    if not cid and site == 'provider' and i and i.lower() in byid and len(share[i.lower()]) == 1 \
                                            and west(n) == west(here[byid[i.lower()]][0]):
                                        cid, how = byid[i.lower()], 'id'  # its own ID, and no other channel uses it
                                    if cid:
                                        pick[cid].append((e, n, how))
                            cid = el.get('channel')
                            if cid in pick:
                                key = keys.get((part, cid))
                                if not key:
                                    n_ch += 1
                                    key = keys[(part, cid)] = f'X-{site}-{n_ch}'
                                    index[key] = dict(site=site, id=cid, name=here.get(cid, [cid])[0], ours=pick[cid])
                                p = ET.Element('programme', start=el.get('start') or '', stop=el.get('stop') or '', channel=key)
                                for t in ('title', 'sub-title', 'desc'):
                                    if el.findtext(t):
                                        ET.SubElement(p, t, lang='en').text = el.findtext(t).strip()
                                if p.find('title') is not None and re.match(r'\d{14}', p.get('start')):
                                    f.write(ET.tostring(p, encoding='unicode').replace('\n', ' ') + '\n')
                                    n_pr += 1
                            el.clear()
                except ET.ParseError as e:
                    print(f'{site} part {part + 1}: file cut short ({e})')
            f.write('</tv>\n')
        print(f'{site}: {n_ch} of our channels, {n_pr} programmes')
        summary[site] = [n_ch, n_pr]
    json.dump(index, open(os.path.join(out, 'extra-index.json'), 'w', encoding='utf-8'), indent=0)
    return summary


if __name__ == '__main__':
    main(*sys.argv[1:4])
