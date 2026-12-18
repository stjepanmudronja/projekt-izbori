"""Read DIP's "Zbirna lista pravovaljanih kandidacijskih lista" (2021, 2025).

No Django: `python -m elections.importers.local_candidates_parse <pdf or txt>`
prints what it reads. A body's PDF (tools/fetch_local_candidates.py) has a
summary (every list with its leader, a page or two; the text layer runs the
list numbers together there, so it is not read), then one page per list:

    HRVATSKA DEMOKRATSKA ZAJEDNICA - HDZ          <- the list: its parties,
    HRVATSKA STRANKA UMIROVLJENIKA - HSU             one per line (a long one wraps)
    Nositelj kandidacijske liste: STIPO VELIĆ
    Kandidatkinje/kandidati:
    1. STIPO VELIĆ
    2. STJEPAN BABIĆ

A page with no "Nositelj" line continues the list before it. The text comes
from tools/pdf_text (PDFKit), cached next to the PDF as text/<name>.txt.
"""
import re
import subprocess
import sys
from pathlib import Path

PDF_TEXT = Path(__file__).resolve().parents[2] / 'tools' / 'pdf_text'
HOLDER = re.compile(r'^Nositelj(?:ica)? (?:kandidacijske )?liste:\s*(.+)$')
CANDIDATES = re.compile(r'^Kandidat(?:kinje|i)?(?:/kandidati)?:?$', re.I)
CANDIDATE = re.compile(r'^(\d*)\s*\.\s+(\D.*)$')
BARE_NUMBER = re.compile(r'^\d+$')


def text_of(pdf):
    """The PDF's text, from the cache when it is newer than the PDF."""
    pdf = Path(pdf)
    if pdf.suffix == '.txt':
        return pdf.read_text()
    cache = pdf.parent / 'text' / (pdf.stem + '.txt')
    if cache.exists() and cache.stat().st_mtime >= pdf.stat().st_mtime:
        return cache.read_text()
    out = subprocess.run([str(PDF_TEXT), str(pdf)], capture_output=True, text=True, check=True).stdout
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(out)
    return out


def parse(text):
    """{'title': str, 'lists': [{'header': [lines], 'holder': str, 'candidates': [(n, name)]}]}"""
    pages = re.split(r'^=====PAGE \d+\s*$', text, flags=re.M)
    pages = [p.strip('\n') for p in pages if p.strip()]
    title = ' '.join(l for l in pages[0].splitlines()[:4] if l.startswith('ZA IZBOR')) if pages else ''
    lists = []
    for page in pages[1:]:
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        has_holder = any(HOLDER.match(l) for l in lines)
        if has_holder and not any(CANDIDATES.match(l) for l in lines):
            continue                     # the summary running over a page (Zagreb's 22 lists)
        if not has_holder:
            # A list running over a page.
            if lists:
                lists[-1]['candidates'] += [(int(m.group(1) or 0), m.group(2).strip())
                                            for m in map(CANDIDATE.match, lines) if m]
            continue
        header, holder, cands, state = [], None, [], 'header'
        for l in lines:
            if BARE_NUMBER.match(l):
                continue                 # Đakovo 2025: the numbers broken onto lines of their own
            if state == 'header':
                m = HOLDER.match(l)
                if m:
                    holder, state = m.group(1).strip(), 'holder'
                else:
                    header.append(l)
            elif state == 'holder':
                if CANDIDATES.match(l):
                    state = 'cands'
            else:
                m = CANDIDATE.match(l)
                if m:
                    cands.append((int(m.group(1) or 0), m.group(2).strip()))
        lists.append({'header': header, 'holder': holder, 'candidates': cands})
    # Đakovo 2025's text layer breaks the numbers apart ("2" / ". NAME",
    # "0. NAME" for 10.), but prints the names in order: number them so.
    for l in lists:
        nums = [n for n, _ in l['candidates']]
        if nums != list(range(1, len(nums) + 1)) and all(n < 10 for n in nums):
            l['candidates'] = [(i, name) for i, (_, name) in enumerate(l['candidates'], 1)]
            l['renumbered'] = True
    return {'title': title, 'lists': lists}


def check(body):
    """Problems: numbering not 1..n, a list without candidates."""
    out = []
    for i, l in enumerate(body['lists'], 1):
        nums = [n for n, _ in l['candidates']]
        if not nums:
            out.append(f'list {i} ({" / ".join(l["header"])[:60]}): no candidates')
        elif nums != list(range(1, len(nums) + 1)):
            out.append(f'list {i} ({" / ".join(l["header"])[:60]}): numbered {nums[:5]}…')
    return out


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        body = parse(text_of(arg))
        print(arg, body['title'])
        for l in body['lists']:
            print(' ', ' / '.join(l['header']), '|', l['holder'], '|', len(l['candidates']), l['candidates'][:2])
        for p in check(body):
            print('  !', p)
