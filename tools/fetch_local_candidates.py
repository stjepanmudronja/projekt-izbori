"""Download the official candidate lists of every council and assembly, 2021 and 2025.

    python tools/fetch_local_candidates.py [--year 2025] [--delay 0.4]

DIP's results archive links, per body, the "Zbirna lista pravovaljanih
kandidacijskih lista" with every list's candidates in order (a text PDF):
    izbori.hr/arhiva-izbora/data/lokalni/<year>/kandidatura/KandidRjeSlu_<kind>_<county>_<town>.pdf
kind: gradsko/općinsko vijeće 08, županijska skupština 06 (2025); 2021 numbers
them 03 and 01. A county assembly's town is 0000; Grad Zagreb's Gradska
skupština is 06/01 under county 21. Towns come from the archive's own code
list (lokalni-<year>-dao.js). 2013 and 2017 publish only the lists and their
leaders (k_08_…pdf), no candidates, so they are not fetched.
Into files/Rezultati_lokalni_izbori/<year>/kandidati/; existing files are skipped.
"""
import argparse
import json
import re
import time
import urllib.request
from pathlib import Path

BASE = 'https://www.izbori.hr/arhiva-izbora/'
ROOT = Path(__file__).resolve().parent.parent / 'files' / 'Rezultati_lokalni_izbori'
YEARS = (2021, 2025)
KIND = {2021: {'vijece': '03', 'skupstina': '01'}, 2025: {'vijece': '08', 'skupstina': '06'}}
HEADERS = {'User-Agent': 'projekt-izbori-fetch/1.0'}


def get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def bodies(year, out):
    """File names; the archive's town codes are saved as towns.json
    ({code: [name, county]}) for import_local_candidates."""
    dao = get(f'{BASE}app/dao/lokalni/lokalni-{year}-dao.js').decode('utf-8-sig', errors='replace')
    block = dao[dao.index('var gradOpcina'):dao.index('var vrsta', dao.index('var gradOpcina'))]
    named = re.findall(r'"code":\s*"(\d{4})",\s*"label":\s*"([^"]*)",\s*"codetop":\s*"(\d\d)"', block)
    (out / 'towns.json').write_text(json.dumps({c: [n, k] for c, n, k in named}, ensure_ascii=False, indent=0))
    towns = [(c, k) for c, _n, k in named]
    k = KIND[year]
    names = [f'KandidRjeSlu_{k["skupstina"]}_{c:02d}_0000.pdf' for c in range(1, 22)]   # 21: Zagreb's Gradska skupština
    names += [f'KandidRjeSlu_{k["vijece"]}_{county}_{code}.pdf' for code, county in towns
              if code not in ('1333', '0021')]
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--year', type=int, choices=YEARS)
    ap.add_argument('--delay', type=float, default=0.4)
    args = ap.parse_args()
    for year in ([args.year] if args.year else YEARS):
        out = ROOT / str(year) / 'kandidati'
        out.mkdir(parents=True, exist_ok=True)
        names = bodies(year, out)
        got = missing = 0
        for name in names:
            target = out / name
            if target.exists():
                continue
            try:
                data = get(f'{BASE}data/lokalni/{year}/kandidatura/{name}')
                if not data.startswith(b'%PDF'):
                    raise ValueError('not a PDF')
                target.write_bytes(data)
                got += 1
            except Exception as e:
                missing += 1
                print(f'{year} {name}: {e}')
            time.sleep(args.delay)
        print(f'{year}: {len(names)} bodies, {got} downloaded, {missing} missing')


if __name__ == '__main__':
    main()
