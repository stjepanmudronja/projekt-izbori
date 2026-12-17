"""Read the current Sabor from sabor.hr: who sits, for which party and club.

No Django imports, so `python -m elections.sabor_current` can check the parse
against the live site without touching the database. `sync_sabor` stores it.

Sources (server-rendered Drupal pages, no API):
- /hr/zastupnici/status-mandata: every MP of the saziv under three headings,
  Aktivan / U mirovanju / Završen, as links to their pages. The index.
- /hr/zastupnici/<slug>: one MP. Each field is its own Drupal view block,
  `view-display-id-<name>`: naslov (name, "(HDZ)"), stranka, klub_zastupnika,
  prethodni_klubovi, izabran (the list elected on), izborna_jedinica,
  manjina, pocetak_mandata, zavrsetak_mandata, promjene_mandata (dormancy and
  replacements, in prose).
The MP list (/hr/zastupnici) shows active MPs only and no club, and the club
pages repeat what the MP pages say, so neither is read.
"""
import html
import re
import sys
import time
import urllib.request
from datetime import date

BASE = 'https://www.sabor.hr'
STATUS_URL = BASE + '/hr/zastupnici/status-mandata'
USER_AGENT = 'Mozilla/5.0 (compatible; ProjektIzbori/1.0; weekly Sabor roster check)'
STATUS_HEADINGS = {'Aktivan': 'aktivan', 'U mirovanju': 'mirovanje', 'Završen': 'zavrsen'}
DELAY = 0.4  # seconds between requests; ~230 pages a run


def fetch(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode('utf-8')
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def _text_lines(fragment):
    s = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', fragment, flags=re.S)
    s = html.unescape(re.sub(r'<[^>]+>', '\n', s)).replace('\xa0', ' ')
    return [ln.strip() for ln in s.split('\n') if ln.strip()]


def parse_status(page):
    """{slug: status} from the status-mandata page."""
    out = {}
    for heading, block in re.findall(r'<h3>([^<]+)</h3>\s*<ul>(.*?)</ul>', page, re.S):
        status = STATUS_HEADINGS.get(heading.strip())
        if not status:
            continue
        # A repeated name gets a Drupal suffix: babic-ante-11-saziv-0.
        for slug in re.findall(r'href="/hr/zastupnici/([a-z0-9-]+-\d+-saziv(?:-\d+)?)"', block):
            out[slug] = status
    return out


def _blocks(page):
    """{view display id: [text lines]} for the MP page's main content."""
    i, j = page.find('<main'), page.find('</main>')
    main = page[i:j] if i >= 0 and j > i else page
    parts = re.split(r'view-display-id-([a-z_0-9]+)', main)
    out = {}
    for k in range(1, len(parts), 2):
        body = parts[k + 1]
        body = body[body.find('>') + 1:]  # drop the rest of the opening tag
        body = re.sub(r'<[^>]*$', '', body)  # and the next block's, cut by the split
        out.setdefault(parts[k], _text_lines(body))
    return out


def _value(lines):
    """Lines after the 'Label:' line; [] when the block is empty."""
    if not lines:
        return []
    return lines[1:] if lines[0].endswith(':') else lines


def _date(s):
    m = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})', s or '')
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def parse_mp(page):
    b = _blocks(page)
    title = b.get('naslov', [])
    name = title[0] if title else ''
    abbr = ''
    if len(title) > 1 and title[1].startswith('('):
        abbr = title[1].strip('()').strip()
    m = re.search(r'<div class="breadcrumb[^"]*">.*?</div>', page, re.S)
    surname_first = ''
    crumbs = _text_lines(m.group(0)) if m else []
    if crumbs:
        surname_first = crumbs[-1]
    last, _, first = surname_first.partition(',')
    if not first:  # fall back on the heading: the last word is the surname
        first, _, last = name.rpartition(' ')
    prev = b.get('prethodni_klubovi', [])
    prev = prev[1:] if prev and prev[0].startswith('Prethodni') else prev
    start = _value(b.get('pocetak_mandata', []))
    end = _value(b.get('zavrsetak_mandata', []))
    return {
        'name': name,
        'first_name': first.strip(),
        'last_name': last.strip(),
        'party_abbr': abbr,
        'party': ' '.join(_value(b.get('stranka', []))),
        'club': '\n'.join(_value(b.get('klub_zastupnika', []))),  # minority MPs sit in two
        'previous_clubs': prev,
        'elected_list': ' '.join(_value(b.get('izabran', []))),
        'district': ' '.join(_value(b.get('izborna_jedinica', []))),
        'minority': ' '.join(_value(b.get('manjina', []))),
        'mandate_start': _date(start[0]) if start else None,
        'mandate_end': _date(end[0]) if end else None,
        'mandate_changes': '\n'.join(_value(b.get('promjene_mandata', []))),
    }


def read_sabor(log=None):
    """Every MP of the current saziv: [{slug, status, ...parse_mp fields}]."""
    statuses = parse_status(fetch(STATUS_URL))
    if len(statuses) < 151:
        raise RuntimeError(f'status-mandata lists only {len(statuses)} MPs; the page layout may have changed')
    members = []
    for n, (slug, status) in enumerate(sorted(statuses.items()), 1):
        time.sleep(DELAY)
        mp = parse_mp(fetch(f'{BASE}/hr/zastupnici/{slug}'))
        if not mp['last_name']:
            raise RuntimeError(f'{slug}: no name on the page; the layout may have changed')
        mp.update(slug=slug, status=status, saziv=int(re.search(r'-(\d+)-saziv(?:-\d+)?$', slug).group(1)))
        members.append(mp)
        if log and n % 25 == 0:
            log(f'  {n}/{len(statuses)}')
    active = sum(1 for m in members if m['status'] == 'aktivan')
    if not 140 <= active <= 151:
        raise RuntimeError(f'{active} active MPs; expected about 151')
    return members


if __name__ == '__main__':
    # Parse check against the live site: python -m elections.sabor_current [slug ...]
    if len(sys.argv) > 1:
        for slug in sys.argv[1:]:
            print(parse_mp(fetch(f'{BASE}/hr/zastupnici/{slug}')))
    else:
        st = parse_status(fetch(STATUS_URL))
        from collections import Counter
        print(len(st), Counter(st.values()))
