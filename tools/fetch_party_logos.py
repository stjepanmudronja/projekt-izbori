"""Fetch the party logos shown on Stranke from Wikimedia Commons.

Writes static/img/logos/<registry number>.<ext> (Commons' own PNG rendering,
at most 480 px wide) and static/party_logos.json with each file's author,
licence and page, as Commons states them. A file Commons no longer holds, or
holds without a licence, stops the run. No third-party packages:

    python tools/fetch_party_logos.py

Look at every new logo before committing: the file name is no proof of what
the picture shows. Colours in static/js/party-colors.js are read from these.
"""
import html
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'static' / 'img' / 'logos'
INDEX = ROOT / 'static' / 'party_logos.json'
API = 'https://commons.wikimedia.org/w/api.php?'
AGENT = {'User-Agent': 'Mozilla/5.0 (compatible; research)'}
WIDTH = 480

# Registry number -> Commons file. No logo of Most, IDS or HDSSB on Commons (Dec 2026).
FILES = {
    3: 'HSLS Logo.svg',
    8: 'HDZ logo.svg',
    9: 'Croatian Peasant Party alt logo.svg',
    19: 'HSP grb.svg',
    45: 'HNS Logo.svg',
    62: 'SNS Croatia logo (2015).png',
    82: 'SBHS Logo.svg',
    88: 'Socijaldemokratska Partija Hrvatske Logo.svg',
    97: 'Grb Hrvatske stranke prava 1861.png',
    100: 'Independent Democratic Serb Party logo 2020.svg',
    101: 'HSU Logo.svg',
    112: 'Logo of the Socialist Labour Party of Croatia.svg',
    114: 'LS Logo.svg',
    154: 'Logo Autochthonous Croatian Party of Rights.svg',
    190: 'Lista za Rijeku.png',
    217: 'Logo BUZ-a.jpg',
    226: 'Ključ Hrvatske logo.png',
    230: 'Logo Piratske Stranke.svg',
    280: "Logo of the Workers' Front (Croatia).svg",
    283: 'Milan-bandic-bm-365.jpg',
    290: 'Centar logo.svg',
    298: 'Nezavisna lista mladih logo.png',
    305: 'Promijenimo Hrvatsku.png',
    321: 'Nova ljevica logo.png',
    325: 'ZagrebJeNAS logo BlueOnWhite.png',
    337: 'Logo of the Independents for Croatia.png',
    346: 'Demokrati logo.png',
    347: 'Logo of the Dalija Orešković and People with a First and Last Name.svg',
    350: 'Možemo! logo.svg',
    359: 'Logo of the Croatian Sovereignists.svg',
    362: 'Domovinski Pokret logo.svg',
    365: 'Fokus logo.svg',
    372: 'Srđ je Grad - logo.png',
    375: 'Log stranka Direkt IMG 6663.png',
    377: 'Nezavisna platforma Sjever.svg',
    394: 'Logo of the Social Democrats (Croatia).png',
    395: 'Logo OIP-a.png',
    401: 'Logo of the Republic (Croatian political party).png',
    404: 'Pravo-i-Pravda-Plavi-logo.png',
    409: 'DOMiNO logo.png',
    426: 'Drito-logo-yellow.svg',
}


def get(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))


def plain(meta, key):
    text = html.unescape(re.sub(r'<[^>]+>', ' ', meta.get(key, {}).get('value', '')))
    text = re.sub(r'\s+', ' ', text).strip()
    # Commons' own boilerplate: the validator badge and the doubled "unknown".
    text = re.sub(r'\s*This W3C-.*$', '', text)
    text = re.sub(r'(?i)unknown( author)?\s*unknown( author)?', 'nepoznat', text)
    return text.replace(' ,', ',').strip(' .')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    titles = list(FILES.values())
    info = {}
    for i in range(0, len(titles), 40):
        query = urllib.parse.urlencode({
            'action': 'query', 'format': 'json', 'prop': 'imageinfo', 'iiurlwidth': WIDTH,
            'iiprop': 'url|extmetadata|size', 'titles': '|'.join('File:' + t for t in titles[i:i + 40])})
        for page in json.loads(get(API + query))['query']['pages'].values():
            if 'imageinfo' in page:
                info[page['title'][5:]] = page['imageinfo'][0]
    index = {}
    for number, name in FILES.items():
        image = info[name]
        meta = image['extmetadata']
        licence = plain(meta, 'LicenseShortName')
        if not licence:
            raise SystemExit(f'{name}: no licence on Commons')
        data = get(image['thumburl'])
        ext = 'png' if data[:4] == b'\x89PNG' else 'jpg' if data[:2] == b'\xff\xd8' else None
        if not ext:
            raise SystemExit(f'{name}: not a PNG or JPEG')
        (OUT / f'{number}.{ext}').write_bytes(data)
        index[number] = {
            'file': f'{number}.{ext}', 'title': name, 'page': image['descriptionurl'],
            'author': plain(meta, 'Artist') or 'nepoznat',
            'license': 'javno dobro' if licence == 'Public domain' else licence,
            'license_url': meta.get('LicenseUrl', {}).get('value', ''),
        }
        time.sleep(0.5)
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n')
    print(f'{len(index)} logos')


if __name__ == '__main__':
    main()
