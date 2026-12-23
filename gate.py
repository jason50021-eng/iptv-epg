#!/usr/bin/env python3
"""Last step before publishing: hold the guide back if it looks wrong, and add the self-check to the report.
Usage: gate.py GUIDE.xml.gz REPORT.md          exits 3 when the guide must not be published"""
import json, os, sys
import selfcheck as S
from audit import audit

HERE = os.path.dirname(os.path.abspath(__file__))
LAST = os.path.join(HERE, 'matching', 'last-good.json')


def main(guide, report):
    ok, bad, unsure = audit(guide)
    c = json.load(open(os.path.join(HERE, 'check.json'), encoding='utf-8'))
    last = json.load(open(LAST)) if os.path.exists(LAST) else {}
    wrong = {b.rsplit(' (', 1)[0] for b in bad} | set(c['tripped'])
    now = dict(wrong=len(wrong), voted_down=c['votes'].get('voted down', 0), sources=c['sources'])
    hold = S.gate(now['wrong'], now['voted_down'], last)
    # a website that suddenly covers far fewer channels than on the last good night
    failing = [f'{s}: {c["sources"].get(s, 0)} channels, was {n}' for s, n in sorted(last.get('sources', {}).items())
               if n >= 20 and c['sources'].get(s, 0) < .6 * n]
    L = ['', '## Self-check', '']
    L += [f'**HELD BACK: {hold}. The last good guide is still up.**', ''] if hold else ['Passed. Published.', '']
    L += ['**Source trouble:** ' + '; '.join(failing), ''] if failing else []
    v = c['votes']
    L += ['Votes: ' + ', '.join(f'{k} {n}' for k, n in v.items()), 'Extra guides: ' + '; '.join(c['notes']),
          'Blanks filled: ' + (', '.join(f'{k} {len(n)}' for k, n in c['filled'].items()) or 'none'), '']
    L += [f'Voted down (the other websites agree with each other, not with ours), {len(c["voted_down"])}:', '']
    L += [f'- {x["name"]}: using {x["site"]}, others say {" and ".join(x["better"])}' for x in c['voted_down']] or ['- none']
    L += ['', f'Tripwires, {len(c["tripped"])}:', '']
    L += [f'- {n}: {"; ".join(h[:3])}' for n, h in c['tripped'].items()] or ['- none']
    L += ['', 'Each website right/wrong: ' + ', '.join(f'{s} {a}/{b}' for s, (a, b) in c['record'].items()),
          '', 'Still blank: ' + '; '.join(c['blank']), '']
    open(report, 'a', encoding='utf-8').write('\n'.join(L))
    print('\n'.join(L[:8]))
    if hold:
        return 3
    json.dump(now, open(LAST, 'w'), indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
