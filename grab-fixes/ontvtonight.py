#!/usr/bin/env python3
"""Fix the dates in iptv-org's ontvtonight grabber before it runs (found Dec 22 2026).

A day's page on ontvtonight.com often starts with the show that was already on at midnight, so its first rows are the
previous evening ("10:50 pm 2026-12-21" on the Dec 22 page). The grabber gives the first row the page's date and moves
to the next day at the first "am" row, so everything on that page comes out 24 hours late.
Fix: rows that start in the evening before the clock wraps belong to the day before the page's date.

Usage: ontvtonight.py EPG_DIR     exits 1 (and changes nothing) if the grabber no longer looks as expected."""
import sys

path = sys.argv[1] + '/sites/ontvtonight.com/ontvtonight.com.config.js'
src = open(path, encoding='utf-8').read()
MARK = 'previousEvening('
if MARK in src:
    sys.exit(print('ontvtonight date fix: already there'))
A = '    const [$, items] = parseItems(content)\n    items.forEach(item => {\n'
B = "  const timeString = $item.find('td:nth-child(1) > h5').text().trim()\n"
if src.count(A) != 1 or src.count(B) != 1:
    sys.exit('ontvtonight date fix: the grabber changed, fix NOT applied (check whether iptv-org fixed it)')
src = src.replace(A, "    const [$, items] = parseItems(content)\n"
                     "    if (previousEvening($, items, date)) date = date.subtract(1, 'd')\n"
                     "    items.forEach(item => {\n")
# the first rows also carry a date in the time cell; keep only the clock time
src = src.replace(B, "  const timeString = clock($item)\n")
src += r'''
function clock($item) {
  const text = $item.find('td:nth-child(1) > h5').text().trim()
  const m = text.match(/\d{1,2}:\d{2}\s*[ap]m/i)

  return m ? m[0].replace(/\s*([ap]m)$/i, ' $1') : text
}

// true when the page opens with shows from the evening before its own date
function previousEvening($, items, date) {
  if (!items.length) return false
  const first = $(items[0])
  const dated = first.find('td:nth-child(1)').text().match(/\d{4}-\d{2}-\d{2}/)
  if (dated) return dated[0] < date.format('YYYY-MM-DD')
  const minutes = items.map(item => {
    const m = clock($(item)).match(/(\d+):(\d+)\s*([ap])m/i)
    return m ? ((m[1] % 12) + (m[3].toLowerCase() === 'p' ? 12 : 0)) * 60 + +m[2] : null
  }).filter(x => x !== null)
  const wrap = minutes.findIndex((x, i) => i > 0 && x < minutes[i - 1])

  return wrap > 0 && minutes[0] >= 18 * 60 && wrap <= 6 && minutes.length - wrap > wrap
}
'''
open(path, 'w', encoding='utf-8').write(src)
print('ontvtonight date fix: applied')
