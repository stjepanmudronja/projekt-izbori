"""Browser smoke checks: the site in a real Chrome, page by page.

The data checks (test_data.py) read the database and the API; these open
every page in Google Chrome (driven by Playwright, headless) and fail on a
console error, an uncaught exception, a page that opens the wrong module or
shows nothing, and on the interactive features breaking. They start the site
themselves on a free port, so no server needs to be running, and they only
read.

Setup (once): pip install -r requirements-dev.txt   (uses the installed Chrome)
Run:          python -m unittest tests.test_browser -v      (~1-2 min)
"""
import threading
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:                       # not installed: skip, don't fail
    sync_playwright = None

import logging

from werkzeug.serving import make_server

from app import app

# Console messages that are not the site's fault.
IGNORED = ()


def setUpModule():
    global server, base, pw, browser
    if sync_playwright is None:
        raise unittest.SkipTest('playwright not installed (pip install -r requirements-dev.txt)')
    logging.getLogger('werkzeug').setLevel(logging.ERROR)      # no request log in the output
    server = make_server('127.0.0.1', 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.launch(channel='chrome', headless=True)
    except Exception as exc:
        pw.stop()
        server.shutdown()
        raise unittest.SkipTest(f'Google Chrome not available: {exc}')


def tearDownModule():
    browser.close()
    pw.stop()
    server.shutdown()


class Page:
    """A fresh page that records every console error and uncaught exception."""

    def __init__(self, path, wait_ms=0, viewport=None, touch=False):
        self.errors = []
        self.page = browser.new_page(viewport=viewport or {'width': 1400, 'height': 900},
                                     **({'has_touch': True, 'is_mobile': True} if touch else {}))
        # A failed request is reported by its URL; Chrome's console line for it names none.
        self.page.on('console', lambda m: m.type == 'error' and 'Failed to load resource' not in m.text
                     and self.errors.append(f'console: {m.text}'))
        self.page.on('response', lambda r: r.status >= 400 and not any(i in r.url for i in IGNORED)
                     and self.errors.append(f'HTTP {r.status}: {r.url.replace(base, "")}'))
        self.page.on('pageerror', lambda e: self.errors.append(f'exception: {e}'))
        self.page.goto(base + path, wait_until='networkidle', timeout=60000)
        if wait_ms:
            self.page.wait_for_timeout(wait_ms)

    def js(self, script, arg=None):
        return self.page.evaluate(script, arg)

    def wait(self, script, timeout=30000):
        self.page.wait_for_function(script, timeout=timeout)

    def close(self):
        self.page.close()


class BrowserTestCase(unittest.TestCase):
    def open(self, path, wait_ms=0, viewport=None, touch=False):
        p = Page(path, wait_ms, viewport, touch)
        self.addCleanup(p.close)
        return p

    def assertNoErrors(self, p):
        self.assertEqual(p.errors, [], 'console errors or exceptions on the page')


class EveryPage(BrowserTestCase):
    PAGES = {
        '/': 'module-home',
        '/politicar': 'module-person',
        '/politicar/3780-franjo-tudman': 'module-person',
        '/prema-lokaciji': 'module-station',
        '/usporedba': 'module-compare',
        '/mjesto/439-klis': 'module-place',
        '/stranke': 'module-parties',
        '/stranke/8-hdz': 'module-parties',
        '/predsjednicki-izbori': 'module-results-predsjednicki',
        '/eu-parlamentarni-izbori': 'module-results-eu',
        '/lokalni-izbori': 'module-results-lokalni',
        '/rezultati-koalicije-sabor': 'module-sabor-analysis',
        '/zupanijski-dom': 'module-sabor-analysis',
        '/izlaznost': 'module-analytics-turnout',
        '/karta': 'module-analytics-map',
        '/snaga-stranaka': 'module-analytics-parties',
        '/zene-u-politici': 'module-analytics-women',
        '/ponovni-izbor': 'module-analytics-incumbency',
        '/najvjerniji': 'module-analytics-loyal',
        '/koalicije': 'module-analytics-coalitions',
        '/promjena-izlaznosti': 'module-analytics-turnout-change',
        '/manjinski-zastupnici': 'module-analytics-minorities',
        '/korisne-poveznice': 'module-links',
        '/stranacki-kompas': 'module-now-compass',
    }

    def test_every_page_opens_without_errors(self):
        for path, panel in self.PAGES.items():
            with self.subTest(path=path):
                p = self.open(path, wait_ms=500)
                active = p.js("document.querySelector('.module-panel.active')?.id")
                self.assertEqual(active, panel)
                text = p.js("document.querySelector('.module-panel.active').innerText.length")
                self.assertGreater(text, 50, 'the page shows next to nothing')
                self.assertNoErrors(p)

    def test_politician_page_shows_the_politician(self):
        p = self.open('/politicar/3780-franjo-tudman')
        p.wait("document.querySelector('#module-person').innerText.includes('TUĐMAN')")
        self.assertNoErrors(p)

    def test_party_page_is_visible(self):
        # It once loaded its data into a box that stayed hidden.
        p = self.open('/stranke/8-hdz')
        p.wait("getComputedStyle(document.getElementById('partyDetail')).display !== 'none'"
               " && document.getElementById('partyDetail').innerText.includes('HRVATSKA DEMOKRATSKA ZAJEDNICA')")
        self.assertNoErrors(p)


class Interactions(BrowserTestCase):
    def test_home_cards(self):
        p = self.open('/')
        p.wait("document.querySelectorAll('#homePresidents .home-card').length === 5", timeout=60000)
        self.assertGreater(p.js("document.querySelectorAll('#homeFigures .home-card').length"), 0)
        self.assertNoErrors(p)

    def test_location_results(self):
        p = self.open('/prema-lokaciji')
        p.wait("selCounty.options.length > 1")
        p.js("""() => { const c = [...selCounty.options].find(o => o.text.startsWith('SPLITSKO'));
                         selCounty.value = c.value; selCounty.dispatchEvent(new Event('change')); }""")
        p.wait("[...selMunicipality.options].some(o => o.text === 'KLIS')")
        p.js("""() => { const m = [...selMunicipality.options].find(o => o.text === 'KLIS');
                         selMunicipality.value = m.value; selMunicipality.dispatchEvent(new Event('change'));
                         btnShowResults.click(); }""")
        p.wait("getComputedStyle(document.getElementById('locationDetailSection')).display !== 'none'"
               " && document.getElementById('locationDetailResults').innerText.length > 500", timeout=60000)
        self.assertNoErrors(p)

    def test_presidential_year(self):
        p = self.open('/predsjednicki-izbori')
        p.wait("!!document.querySelector('#module-results-predsjednicki .results-year-btn[data-year=\"2024\"]')")
        p.js("document.querySelector('#module-results-predsjednicki .results-year-btn[data-year=\"2024\"]').click()")
        p.wait("document.querySelector('#module-results-predsjednicki .results-area').innerText.includes('ZORAN MILANOVIĆ')")
        self.assertNoErrors(p)

    def test_sabor_hemicycle(self):
        p = self.open('/rezultati-koalicije-sabor')
        p.wait("!!document.querySelector('.sa-year-btn[data-year=\"2024\"]')")
        p.js("document.querySelector('.sa-year-btn[data-year=\"2024\"]').click()")
        p.wait("document.querySelectorAll('#saActualHemicycle circle').length === 151", timeout=60000)
        self.assertNoErrors(p)

    def test_simulator_exclude_in_one_district(self):
        """"Isključi iz ove jedinice": the party's votes leave that district
        only, its 14 seats go to the others, and every other district stays."""
        p = self.open('/rezultati-koalicije-sabor')
        p.wait("!!document.querySelector('.sa-year-btn[data-year=\"2024\"]')")
        p.js("document.querySelector('.sa-year-btn[data-year=\"2024\"]').click()")
        p.wait("_saState.computed && _saState.year === 2024", timeout=60000)
        r = p.js("""() => {
            const c = () => _saState.computed.districts;
            const before = c().map(d => JSON.stringify(d.distSeats));
            const d0 = _saState.rawData.districts[0];
            const dp = d0.lists.find(l => (l.group || '').includes('DOMOVINSKI'));
            const group = _saState.merges[dp.name], total = c()[0].totalVotes;
            excludeSAPartyInDistrict(d0.name, group);
            const out = { votesGone: total - c()[0].totalVotes === dp.votes, dpSeats: c()[0].distSeats[group] || 0,
                          seats: Object.values(c()[0].distSeats).reduce((a, b) => a + b, 0),
                          othersSame: c().slice(1).every((d, i) => JSON.stringify(d.distSeats) === before[i + 1]),
                          shown: document.getElementById('saDist0').innerText.includes('isključena iz ove jedinice') };
            includeSAPartyInDistrict(d0.name, group);
            out.restored = c().every((d, i) => JSON.stringify(d.distSeats) === before[i]);
            return out;
        }""")
        self.assertEqual(r, {'votesGone': True, 'dpSeats': 0, 'seats': 14, 'othersSame': True, 'shown': True, 'restored': True})
        self.assertNoErrors(p)

    def test_simulator_include_under_threshold_in_one_district(self):
        """The green ⊕ lets a party under 5 % in where it is clicked only; the
        ⊞ beside it everywhere."""
        p = self.open('/rezultati-koalicije-sabor')
        p.wait("!!document.querySelector('.sa-year-btn[data-year=\"2024\"]')")
        p.js("document.querySelector('.sa-year-btn[data-year=\"2024\"]').click()")
        p.wait("_saState.computed && _saState.year === 2024", timeout=60000)
        r = p.js("""() => {
            const c = () => _saState.computed.districts;
            const before = c().map(d => JSON.stringify(d.distSeats));
            const d0 = _saState.rawData.districts[0];
            const group = _saState.merges[d0.lists.find(l => l.name.startsWith('FOKUS')).name];
            const under = () => c().filter(d => d.belowThreshold.has(group)).length;
            const underBefore = under();
            forceIncludeSAPartyInDistrict(d0.name, group);
            const out = { lessUnderByOne: underBefore - under() === 1, inHere: !c()[0].belowThreshold.has(group),
                          othersSame: c().slice(1).every((d, i) => JSON.stringify(d.distSeats) === before[i + 1]),
                          seats: Object.values(c()[0].distSeats).reduce((a, b) => a + b, 0),
                          shown: document.getElementById('saDist0').innerText.includes('uključena u ovoj jedinici') };
            unforceIncludeSAPartyInDistrict(d0.name, group);
            out.restored = c().every((d, i) => JSON.stringify(d.distSeats) === before[i]);
            forceIncludeSAParty(group);
            out.everywhere = under() === 0;
            unforceIncludeSAParty(group);
            return out;
        }""")
        self.assertEqual(r, {'lessUnderByOne': True, 'inHere': True, 'othersSame': True, 'seats': 14,
                             'shown': True, 'restored': True, 'everywhere': True})
        self.assertNoErrors(p)

    def test_simulator_link_round_trip(self):
        """Kopiraj poveznicu: a link with every kind of change (merge, both
        exclusions, both inclusions under 5 %, skakači) opens the same simulation."""
        snap = """JSON.stringify({ seats: _saState.computed.totalSeats, j: _saState.jumpers,
            x: [..._saState.excluded].sort(), f: [..._saState.forceInclude].sort(),
            m: Object.entries(_saState.merges).filter(([k, v]) => v !== _saState.initialGroups[k]) })"""
        p = self.open('/rezultati-koalicije-sabor')
        p.wait("!!document.querySelector('.sa-year-btn[data-year=\"2020\"]')")
        p.js("document.querySelector('.sa-year-btn[data-year=\"2020\"]').click()")
        p.wait("_saState.computed && _saState.year === 2020", timeout=60000)
        link = p.js("""() => {
            const raw = _saState.rawData, d0 = raw.districts[0], d2 = raw.districts[2];
            const g = n => _saState.merges[raw.districts.flatMap(d => d.lists).find(l => l.name.includes(n)).name];
            mergeSAParties(g('MOST'), g('DOMOVINSKI'));
            excludeSAPartyInDistrict(d0.name, g('MOŽEMO'));
            excludeSAParty(g('PAMETNO'));
            forceIncludeSAPartyInDistrict(d2.name, g('FOKUS'));
            forceIncludeSAParty(g('STRANKA S IMENOM'));
            _saState.jumpers[g('HRVATSKA DEMOKRATSKA')] = -2; _saState.jumpers[g('DOMOVINSKI')] = 2;
            computeAndRenderSA();
            return simulationHash();
        }""")
        before = p.js(snap)
        q = self.open('/rezultati-koalicije-sabor' + link)
        q.wait("document.getElementById('saLinkNote').style.display === ''", timeout=60000)
        self.assertEqual(q.js(snap), before)
        self.assertIn('podijeljena simulacija', q.js("document.getElementById('saLinkNote').innerText"))
        self.assertNoErrors(q)
        # A link made on other data is recognised and not half-applied.
        r = self.open('/rezultati-koalicije-sabor#simulacija=2020;n=5;x=1')
        r.wait("document.getElementById('saLinkNote').style.display === ''", timeout=60000)
        self.assertEqual(r.js("_saState.excluded.size"), 0)

    def test_women_page(self):
        p = self.open('/zene-u-politici')
        p.wait("document.getElementById('wArea').style.display === '' && !!Chart.getChart('wChart')", timeout=60000)
        self.assertEqual(p.js("document.querySelectorAll('#wTiles .w-tile').length"), 4)
        p.js("document.querySelector('[data-w-which=\"candidates\"]').click()")
        self.assertEqual(p.js("document.getElementById('wChartTitle').textContent"), 'Udio žena među kandidatima')
        # A table row opens that election's party comparison.
        p.js("document.querySelector('[data-w-party=\"eu-2019\"]').click()")
        self.assertEqual(p.js("document.getElementById('wPartyElection').value"), 'eu-2019')
        self.assertGreater(p.js("Chart.getChart('wPartyChart').data.labels.length"), 3)
        # The finer cuts: offices, place on the list, the county map, list leaders.
        self.assertEqual(p.js("document.querySelectorAll('#wOffices tr').length"), 5)
        self.assertEqual(p.js("Chart.getChart('wPosChart').data.labels.length"), 3)
        p.wait("document.querySelectorAll('#wMap path[id^=\"HR-\"]').length === 21")
        self.assertEqual(p.js("document.querySelectorAll('#wCounties tr').length"), 21)
        self.assertTrue(p.js("[...document.querySelectorAll('#wMap path[id^=\"HR-\"]')].every(x => x.style.fill.startsWith('rgb'))"))
        p.js("document.getElementById('wCountyYear').value = 'all'; renderWomenCounties()")
        self.assertEqual(p.js("document.querySelectorAll('#wLeaders tr').length"), 3)
        self.assertNoErrors(p)

    def test_incumbency_page(self):
        p = self.open('/ponovni-izbor')
        p.wait("document.getElementById('incArea').style.display === '' && !!Chart.getChart('incChart')", timeout=60000)
        all_rows = p.js("document.querySelectorAll('#incDefeated tr').length")
        p.js("document.querySelector('[data-inc-kind=\"zupanija\"]').click()")
        self.assertLess(p.js("document.querySelectorAll('#incDefeated tr').length"), all_rows)
        self.assertIn('župani', p.js("document.getElementById('incLongTitle').textContent"))
        # By county: the map is coloured, and a county narrows every list to it.
        p.js("document.querySelector('[data-inc-kind=\"sve\"]').click()")
        p.wait("document.querySelectorAll('#incMap path[id^=\"HR-\"]').length === 21")
        self.assertEqual(p.js("document.querySelectorAll('#incCounties tr').length"), 21)
        self.assertTrue(p.js("[...document.querySelectorAll('#incMap path[id^=\"HR-\"]')].every(x => x.style.fill.startsWith('rgb'))"))
        p.js("document.getElementById('incCloseYear').value = '2025'; renderIncClose()")
        all_close = p.js("document.querySelectorAll('#incClose tr').length")
        p.js("document.querySelector('#incMap #HR-05').dispatchEvent(new MouseEvent('click', { bubbles: true }))")
        self.assertEqual(p.js("_inc.county"), '05')
        self.assertLess(p.js("document.querySelectorAll('#incClose tr').length"), all_close)
        self.assertIn('VARAŽDINSKA', p.js("document.getElementById('incClose').textContent"))
        p.js("document.querySelector('.inc-county-filter .badge').click()")
        self.assertIsNone(p.js("_inc.county"))
        self.assertEqual(p.js("document.querySelectorAll('#incClose tr').length"), all_close)
        # By municipality: every općina and grad coloured by its outcome, the
        # legend counting each place once (island towns are drawn in pieces).
        p.wait("_inc.placesYear === '2025' && document.querySelector('#incMuniLegend').textContent.includes('556')", timeout=60000)
        self.assertEqual(p.js("new Set([...document.querySelectorAll('#incMuniMap path')].filter(x => x.style.fill !== 'rgb(233, 236, 239)').map(x => x.dataset.id)).size"), 556)
        p.js("document.querySelector('[data-inc-kind=\"grad\"]').click()")
        self.assertIn('128 gradova', p.js("document.getElementById('incMuniLegend').textContent"))
        p.js("document.getElementById('incMuniYear').value = '2013'")
        p.js("document.getElementById('incMuniYear').dispatchEvent(new Event('change'))")
        p.wait("_inc.placesYear === '2013'", timeout=30000)
        self.assertNoErrors(p)

    def test_loyalty_medal(self):
        p = self.open('/politicar')
        p.wait("typeof loadDetail === 'function'", timeout=60000)
        p.js("fetch('/api/search?q=pe%C4%91a%20grbin&type=person').then(r => r.json()).then(l => loadDetail('person', l[0].id))")
        p.wait("!!document.querySelector('.loyalty-medal')", timeout=60000)
        self.assertIn('Vjeran stranci', p.js("document.querySelector('.loyalty-medal').textContent"))
        self.assertIn('SDP', p.js("document.querySelector('.loyalty-note').textContent"))
        self.assertNoErrors(p)

    def test_list_results_on_the_politician_chart(self):
        """Council lists are drawn apart from personal votes: the Stubičke Toplice
        Ivan Hren (HDZ list leader 2005/2009, on HDZ lists in 2021 and 2025) has
        lists only, his 1990 namesake personal votes only."""
        for label, lists in (('Stubičke Toplice', True), ('Zagreb, 1990.', False)):
            p = self.open('/politicar')
            p.wait("typeof loadDetail === 'function'", timeout=60000)
            p.js("fetch('/api/search?q=ivan%20hren&type=person').then(r => r.json())"
                 f".then(l => loadDetail('person', l.find(x => x.name === 'IVAN HREN' && x.label.startsWith('{label}')).id))")
            chart = "Chart.getChart(document.querySelector('#module-person .votes-chart'))"
            p.wait(f"!!{chart}", timeout=60000)
            self.assertEqual(p.js(f"{chart}.data.datasets.map(d => !!d._lists)"), [lists])
            self.assertEqual(p.js("document.querySelector('#module-person .chart-list-note').style.display"),
                             '' if lists else 'none')
            if lists:
                self.assertEqual(p.js(f"{chart}.data.datasets[0].data"), [6.2, 11.8, 26.5, 11.9])
            self.assertNoErrors(p)

    def test_coverage_page(self):
        p = self.open('/pokrivenost-podataka')
        p.wait("document.getElementById('covArea').style.display === '' && document.querySelectorAll('#covMatrix td[data-cov]').length > 50", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Pokrivenost podataka · Projekt Izbori')
        self.assertEqual(p.js("document.querySelectorAll('#covMatrix td[data-cov]').length"), p.js("_cov.data.cells.length"))
        p.js("document.querySelector('#covMatrix td[data-cov=\"sabor:2000\"]').click()")
        self.assertIn('table-active', p.js("document.querySelector('#covTable tr[data-cov=\"sabor:2000\"]').className"))
        # A year opens that election's results.
        p.js("document.querySelector('[data-cov-open=\"eu:2024\"]').click()")
        p.wait("document.querySelector('#module-results-eu').classList.contains('active')")

    def test_most_loyal_page(self):
        p = self.open('/najvjerniji')
        p.wait("document.getElementById('lyArea').style.display === '' && document.querySelectorAll('#lyRows tr').length > 50", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Najvjerniji stranci · Projekt Izbori')
        p.js("document.querySelector('[data-ly-status=\"now\"]').click()")
        self.assertTrue(p.js("[...document.querySelectorAll('#lyRows tr')].every(tr => !tr.textContent.includes('bez nastupa od'))"))
        p.js("const s = document.getElementById('lyParty'); s.value = [...s.options].find(o => o.text === 'SDP').value; s.dispatchEvent(new Event('change'))")
        self.assertTrue(p.js("[...document.querySelectorAll('#lyRows .bar-label-link')].some(a => a.textContent.includes('Grbin'))"))
        self.assertNoErrors(p)

    def test_coalitions_page(self):
        p = self.open('/koalicije')
        p.wait("typeof _co !== 'undefined' && !!_co.detail && document.querySelectorAll('#coGrid td[data-co-cell]').length > 10", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Koalicije · Projekt Izbori')
        # A partner's name makes it the party shown.
        p.js("[...document.querySelectorAll('#coGrid [data-co-party]')].find(a => a.textContent.trim() === 'SDP').click()")
        p.wait("_co.detail && _co.detail.registry_number === 88")
        p.js("document.querySelector('[data-co-scope=\"local\"]').click()")
        self.assertGreater(p.js("document.querySelectorAll('#coGrid td[data-co-cell]').length"), 50)
        p.js("document.querySelector('#coGrid td[data-co-cell]').click()")
        self.assertIn('zajedno na', p.js("document.getElementById('coDetail').textContent"))
        self.assertNoErrors(p)

    def test_party_partners(self):
        p = self.open('/stranke/88-sdp')
        p.wait("!!document.querySelector('#partyPartners .party-coalitions-link')", timeout=60000)
        self.assertIn('HNS', p.js("document.getElementById('partyPartners').textContent"))
        p.js("document.querySelector('.party-coalitions-link').click()")
        p.wait("document.getElementById('module-analytics-coalitions').classList.contains('active') && _co.detail && _co.detail.registry_number === 88", timeout=60000)
        p.js("document.querySelector('[data-co-scope=\"executive\"]').click()")
        self.assertGreater(p.js("document.querySelectorAll('#coGrid td[data-co-cell]').length"), 30)
        p.js("document.querySelector('#coGrid td[data-co-cell]').click()")
        self.assertIn('predložili', p.js("document.getElementById('coDetail').textContent"))
        self.assertNoErrors(p)

    def test_medal_links_to_most_loyal(self):
        p = self.open('/politicar/1827-zlatko-komadina')
        p.wait("!!document.querySelector('.loyalty-rank')", timeout=60000)
        self.assertIn('najdulji niz u stranci SDP', p.js("document.querySelector('.loyalty-rank').textContent"))
        p.js("document.querySelector('.loyalty-rank').click()")
        p.wait("document.getElementById('module-analytics-loyal').classList.contains('active') && !!document.querySelector('#lyRows tr.table-warning')", timeout=60000)
        self.assertEqual(p.js("document.querySelector('#lyRows tr.table-warning').dataset.person"), '1827')
        self.assertEqual(p.js("document.getElementById('lyParty').selectedOptions[0].text"), 'SDP')
        self.assertNoErrors(p)

    def test_turnout_change_page(self):
        p = self.open('/promjena-izlaznosti')
        p.wait("typeof _tc !== 'undefined' && _tc.data && _tc.mapsReady && document.querySelectorAll('#tcUp .tc-li').length >= 10", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Promjena izlaznosti · Projekt Izbori')
        # Three maps coloured, the party bars, the flips list.
        for m in ('tcMapTurnout', 'tcMapGain', 'tcMapFlip'):
            self.assertTrue(p.js(f"[...document.querySelectorAll('#{m} use')].some(u => u.style.fill && u.style.fill !== 'rgb(233, 236, 239)')"), m)
        self.assertGreaterEqual(p.js("document.querySelectorAll('#tcParties .tc-bar-row').length"), 5)
        self.assertGreater(p.js("document.querySelectorAll('#tcFlips .tc-li').length"), 5)
        # A county narrows the lists and dims the rest of the maps.
        p.js("const s = document.getElementById('tcCounty'); s.value = s.options[1].value; s.dispatchEvent(new Event('change'))")
        self.assertTrue(p.js("document.querySelectorAll('#tcMapTurnout use.dim').length > 100"))
        # Najpromjenjivija mjesta loads when opened.
        p.js("document.getElementById('tvCard').open = true")
        p.wait("document.querySelectorAll('#tvRows svg.tc-spark').length > 5", timeout=60000)
        # A place opens Prema lokaciji on the two elections compared only.
        p.js("document.querySelector('#tcUp .tc-place').click()")
        p.wait("document.getElementById('module-station').classList.contains('active') && _rawData.station && document.getElementById('locationDetailSection').style.display === 'block'", timeout=60000)
        shown = p.js("filterResults(_rawData.station, 'station').map(e => `${e.election_type} ${e.year}`)")
        self.assertEqual(sorted(shown), ['Parlamentarni izbori 2020', 'Parlamentarni izbori 2024'])
        self.assertIn('Sabor 2020.', p.js("document.getElementById('locationOnlyNote').textContent"))
        p.js("document.getElementById('locationOnlyClear').click()")
        self.assertGreater(p.js("filterResults(_rawData.station, 'station').length"), 2)
        self.assertNoErrors(p)

    def test_minorities_page(self):
        p = self.open('/manjinski-zastupnici')
        p.wait("typeof _mn !== 'undefined' && _mn.chart && document.querySelectorAll('#mnPlaces tr .tc-place').length > 10", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Manjinski zastupnici · Projekt Izbori')
        self.assertIn('Pupovac', p.js("document.getElementById('mnRows').textContent"))
        p.js("document.querySelector('[data-mn-group=\"talijanska\"]').click()")
        p.wait("document.getElementById('mnRows').textContent.includes('Radin')")
        self.assertNoErrors(p)

    def test_town_turnout_change(self):
        p = self.open('/mjesto/439-klis')
        p.wait("document.querySelectorAll('#placeTurnoutChange .ptc-row').length >= 3", timeout=60000)
        p.js("document.querySelector('#placeTurnoutChange .ptc-row[data-ptc^=\"sabor\"]').click()")
        p.wait("document.getElementById('module-analytics-turnout-change').classList.contains('active') && _tc.data && _tc.data.election.kind === 'sabor'", timeout=60000)
        self.assertEqual(p.js("document.getElementById('tcCounty').selectedOptions[0].text"), 'Splitsko-dalmatinska županija')
        self.assertNoErrors(p)

    def test_izlaznost_minority_switch(self):
        p = self.open('/izlaznost')
        p.wait("typeof izl !== 'undefined' && izl.chart", timeout=60000)
        with p.page.expect_request(lambda r: '/api/analytics/turnout' in r.url and 'minority=1' in r.url):
            p.js("const c = document.getElementById('izlMinority'); c.checked = true; c.dispatchEvent(new Event('change'))")
        self.assertNoErrors(p)

    def test_top_search(self):
        p = self.open('/izlaznost')
        p.page.fill('#topSearchInput', 'milanovic zoran')
        p.wait("document.querySelectorAll('#topSearchResults .ts-item').length > 0")
        self.assertEqual(p.js("document.querySelector('#topSearchResults .ts-item span').textContent"), 'Zoran Milanović')
        p.page.press('#topSearchInput', 'Enter')
        p.wait("document.getElementById('module-person').classList.contains('active') && location.pathname.startsWith('/politicar/')", timeout=30000)
        # A place and a party, by click.
        p.page.fill('#topSearchInput', 'klis')
        p.wait("[...document.querySelectorAll('#topSearchResults .ts-item')].some(a => a.textContent.includes('Klis'))")
        p.js("[...document.querySelectorAll('#topSearchResults .ts-item')].find(a => a.textContent.startsWith('Klis')).click()")
        p.wait("location.pathname.startsWith('/mjesto/439')", timeout=30000)
        p.page.fill('#topSearchInput', 'možemo')
        p.wait("[...document.querySelectorAll('#topSearchResults .ts-head')].some(h => h.textContent === 'Stranke')")
        p.js("[...document.querySelectorAll('#topSearchResults .ts-item')].find(a => a.querySelector('.bi-flag')).click()")
        p.wait("location.pathname.startsWith('/stranke/')", timeout=30000)
        self.assertNoErrors(p)

    def test_party_timeline(self):
        p = self.open('/stranke/8-hdz')
        p.wait("typeof _pp !== 'undefined' && !!_pp.chart", timeout=60000)
        p.js("document.getElementById('ppChart').scrollIntoView({block: 'center', behavior: 'instant'})")
        p.page.wait_for_timeout(300)
        # Click the tallest "left" bar: the Otišli tab, filtered to that year.
        x, y, year = p.js("""(() => { const meta = _pp.chart.getDatasetMeta(1); const d = _pp.chart.data.datasets[1].data;
            const i = d.indexOf(Math.min(...d)); const r = _pp.chart.canvas.getBoundingClientRect();
            return [r.left + meta.data[i].x, r.top + (meta.data[i].y + meta.data[i].base) / 2, parseInt(_pp.chart.data.labels[i])]; })()""")
        p.page.mouse.click(x, y)
        p.wait("_pp.tab === 'left' && _pp.year !== null")
        self.assertEqual(p.js("_pp.year"), year)
        self.assertTrue(p.js(f"[...document.querySelectorAll('#partyPeople tbody tr td:nth-child(2)')].every(td => td.textContent === '{year}.')"))
        p.js("document.getElementById('ppYear').click()")
        self.assertIsNone(p.js("_pp.year"))
        self.assertNoErrors(p)

    def test_touch_preview(self):
        """On a touch screen the first tap on a town shows its box, the second opens it."""
        p = self.open('/karta', viewport={'width': 390, 'height': 844}, touch=True)
        p.wait("typeof _map !== 'undefined' && _map.ready && !!_map.data", timeout=60000)
        # A point on a town with results (a shape's middle may be off the shape).
        x, y = p.js("""(() => { const path = [...document.querySelectorAll('#mapSvgWrap path[data-id]')]
            .find(q => _map.data.munis[q.dataset.id] && q.getBoundingClientRect().width > 20);
            path.scrollIntoView({block: 'center', behavior: 'instant'}); const r = path.getBoundingClientRect();
            for (let i = 1; i < 10; i++) for (let j = 1; j < 10; j++) {
                const x = r.left + r.width * i / 10, y = r.top + r.height * j / 10;
                if (document.elementFromPoint(x, y) === path) return [x, y];
            } })()""")
        p.page.touchscreen.tap(x, y)
        p.page.wait_for_timeout(300)
        self.assertEqual(p.js("document.getElementById('mapTooltip').style.display"), 'block')
        self.assertIn('Dodirni još jednom', p.js("document.getElementById('mapTooltip').textContent"))
        self.assertTrue(p.js("document.getElementById('module-analytics-map').classList.contains('active')"))
        p.page.touchscreen.tap(x, y)
        p.wait("!document.getElementById('module-analytics-map').classList.contains('active')", timeout=30000)
        self.assertNoErrors(p)

    def test_phone_width(self):
        """At phone width the sidebar is a drawer and no page is wider than the screen."""
        phone = {'width': 390, 'height': 844}
        for path in ('/', '/prelasci', '/ponovni-izbor', '/pokrivenost-podataka', '/izlaznost', '/prema-lokaciji', '/stranke/88-sdp', '/korisne-poveznice', '/stranacki-kompas'):
            with self.subTest(path=path):
                p = self.open(path, wait_ms=1500, viewport=phone)
                self.assertLessEqual(p.js("document.documentElement.scrollWidth"), 390)
        self.assertFalse(p.js("document.body.classList.contains('sidebar-open')"))
        self.assertLess(p.js("document.querySelector('.sidebar').getBoundingClientRect().right"), 1)
        p.js("document.getElementById('sidebarToggle').click()")
        p.page.wait_for_timeout(400)
        self.assertGreater(p.js("document.querySelector('.sidebar').getBoundingClientRect().right"), 200)
        p.js("document.querySelector('.sidebar-nav a[data-module=\"analytics-loyal\"]').click()")
        self.assertFalse(p.js("document.body.classList.contains('sidebar-open')"))
        p.wait("document.getElementById('module-analytics-loyal').classList.contains('active')")

    def test_party_compass(self):
        """Answering like a party puts that party first; its reasons open; no page is too wide."""
        p = self.open('/stranacki-kompas', viewport={'width': 390, 'height': 844})
        p.wait("document.querySelectorAll('#kpQuestions .kp-q').length === 19")
        self.assertTrue(p.js("document.getElementById('kpShow').disabled"))
        for party in ('hdz', 'mozemo', 'dp'):
            p.js("""(party) => {
                _kompas.data.questions.forEach(q => {
                    const pos = q.positions[party];
                    const v = pos ? Math.round(pos.value) : 0;
                    const b = document.querySelector(`[data-kp-q="${q.key}"][data-kp-v="${v}"]`);
                    if (b.getAttribute('aria-pressed') !== 'true') b.click();
                }); }""", party)
            if party == 'hdz':
                p.js("document.getElementById('kpShow').click()")
            self.assertEqual(p.js("document.querySelector('#kpResult .kp-row').dataset.kpParty"), party)
        p.js("document.querySelector('#kpResult .kp-row').click()")
        self.assertGreater(p.js("document.querySelectorAll('#kpResult .kp-why').length"), 10)
        self.assertIn('Fokus', p.js("document.getElementById('kpFew').innerText"))
        for tab in ('parties', 'table', 'quiz'):
            p.js("t => document.querySelector(`[data-kp-tab=\"${t}\"]`).click()", tab)
            self.assertLessEqual(p.js("document.documentElement.scrollWidth"), 390, tab)
        self.assertNoErrors(p)

    def test_party_colours(self):
        page = self.open('/stranke').page
        page.wait_for_selector('#partyColorRows tr', state='attached')
        # The parties of one Sabor keep their own colour, each apart from the rest.
        names = ['HRVATSKA DEMOKRATSKA ZAJEDNICA - HDZ, HSLS', 'SDP', 'MOST', 'DP', 'MOŽEMO!', 'IDS', 'HSS', 'HSU', 'SDSS',
                 'HNS', 'HSLS', 'FOKUS', 'CENTAR', 'NPS', 'DOMINO', 'HRVATSKI SUVERENISTI']
        colors = page.evaluate('n => colorsForParties(n)', names)
        self.assertEqual([colors[names[0]], colors['SDP'], colors['MOST']], ['#245ba7', '#ee161f', '#f67038'])
        self.assertEqual(colors['NPS'], '#0f2738')          # its green is HSS's: its logo's dark blue
        for n in [x for x in names[1:] if x != 'NPS']:
            self.assertEqual(colors[n], page.evaluate('n => partyColor(n)', n), n)
        self.assertGreaterEqual(page.evaluate(
            'c => Math.min(...c.flatMap((a, i) => c.slice(i + 1).map(b => colorDistance(a, b))))', list(colors.values())), 8)
        # The smaller of two alike changes: HSP 1861's logo has HSP's red.
        order = page.evaluate("[colorsForParties(['DP', 'SDP', 'HRVATSKA STRANKA PRAVA - HSP', 'A - HSP'])]")[0]
        self.assertEqual(order['HRVATSKA STRANKA PRAVA - HSP'], '#00248d')
        self.assertNotIn(order['A - HSP'], ('#00298c', '#dd0000'))
        # A compound abbreviation is another party.
        self.assertIsNone(page.evaluate("partyColor('AUTOHTONA - HRVATSKA SELJAČKA STRANKA - A - HSS')"))
        # Candidates: the first proposer's colour; Primorac stood alone in 2009; Peović's red is Milanović's.
        got = page.evaluate('''[['ZORAN MILANOVIĆ', 2024], ['DRAGAN PRIMORAC', 2024], ['IVANA KEKIN', 2024], ['STJEPAN MESIĆ', 2005]]
            .map(([n, y]) => partyColor(n, y))''')
        self.assertEqual(got, ['#ee161f', '#245ba7', '#c3d746', '#ee161f'])
        neutral = page.evaluate('''[['DRAGAN PRIMORAC', 2009], ['KATARINA PEOVIĆ', 2019], ['MARIJA SELAK RASPUDIĆ', 2024]]
            .every(([n, y]) => CANDIDATE_NEUTRALS.includes(partyColor(n, y)))''')
        self.assertTrue(neutral)

    def test_every_presidential_candidate_has_a_colour(self):
        page = self.open('/stranke').page
        page.wait_for_selector('#partyRows tr')
        missing = page.evaluate('''async () => {
            const out = [];
            let seen = 0;
            for (const year of Object.keys(PRESIDENTIAL_PROPOSERS)) {
                const d = await fetch(`/api/map/data?kind=predsjednicki&year=${year}&round=1`).then(r => r.json());
                (d.parties || []).forEach(p => { seen++; if (!candidateColor(p.key, year)) out.push(`${p.key} ${year}`); });
            }
            return [seen, out];
        }''')
        self.assertGreater(missing[0], 40)
        self.assertEqual(missing[1], [])

    def test_party_people(self):
        p = self.open('/stranke/88-sdp')
        p.wait("!!document.querySelector('#ppTabs')", timeout=60000)
        self.assertIn('Vjerni stranci', p.js("document.querySelector('#ppTabs').textContent"))
        self.assertTrue(p.js("[...document.querySelectorAll('#partyPeople .bar-label-link')].some(a => a.textContent.includes('Grbin'))"))
        p.js("document.querySelector('[data-pp-tab=\"left\"]').click()")
        self.assertGreater(p.js("document.querySelectorAll('#partyPeople tbody tr').length"), 5)
        shown = p.js("document.querySelectorAll('#partyPeople tbody tr').length")
        p.js("const c = document.getElementById('ppElected'); c.checked = false; c.dispatchEvent(new Event('change', {bubbles: true}))")
        self.assertGreaterEqual(p.js("document.querySelectorAll('#partyPeople tbody tr').length"), shown)

    def test_switchers_page(self):
        p = self.open('/prelasci')
        p.wait("document.getElementById('swArea').style.display === '' && document.querySelectorAll('#swPeople tr').length > 10", timeout=60000)
        self.assertEqual(p.js("document.title"), 'Prelasci između stranaka · Projekt Izbori')
        elected = p.js("swPeople().length")
        p.js("document.querySelector('[data-sw-who=\"all\"]').click()")
        self.assertGreater(p.js("swPeople().length"), elected)
        # A move in the table narrows the list to the people who made it.
        p.js("document.querySelector('#swFlows tr[data-sw-flow]').click()")
        n = p.js("swPeople().filter(swMatches).length")
        self.assertEqual(p.js("document.querySelectorAll('#swPeople tr').length"), min(n, 60))
        self.assertTrue(p.js("!!document.querySelector('#swFilter .badge')"))
        p.js("document.querySelector('#swFilter .badge').click()")
        self.assertIsNone(p.js("_sw.filter"))
        p.js("const s = document.getElementById('swSearch'); s.value = 'Penava'; s.dispatchEvent(new Event('input'))")
        self.assertIn('Penava', p.js("document.getElementById('swPeople').textContent"))
        self.assertNoErrors(p)

    def test_tab_title_follows_what_is_shown(self):
        p = self.open('/mjesto/439-klis')
        p.wait("document.title === 'Klis · Projekt Izbori'", timeout=60000)
        p.js("activateModule('analytics-incumbency', { pushState: true })")
        self.assertEqual(p.js("document.title"), 'Ponovni izbor · Projekt Izbori')
        p.js("activateModule('parties', { pushState: true, focusInput: false }); openParty(8, { push: true })")
        p.wait("document.title === 'Hrvatska demokratska zajednica (HDZ) · Projekt Izbori'", timeout=30000)
        p.js("activateModule('person', { pushState: true, focusInput: false }); loadDetail('person', 1952)")
        p.wait("document.title === 'Jakov Vetma · Projekt Izbori'", timeout=30000)
        p.js("activateModule('home', { pushState: true, focusInput: false })")
        self.assertEqual(p.js("document.title"), 'Projekt Izbori')
        self.assertNoErrors(p)

    def test_map_swing(self):
        p = self.open('/karta')
        p.wait("document.getElementById('mapTitle').textContent.length > 0", timeout=60000)
        p.js("document.querySelector('#mapModeGroup button[data-mode=\"swing\"]').click()")
        p.wait("document.getElementById('mapTitle').textContent.startsWith('Promjena:')", timeout=60000)
        self.assertGreater(p.js("[...document.querySelectorAll('#mapSvgWrap path')].filter(x => x.style.fill.startsWith('rgb')).length"), 500)
        self.assertNoErrors(p)

    def test_party_strength(self):
        p = self.open('/snaga-stranaka')
        p.wait("document.querySelectorAll('#psChips .ps-chip').length > 5")
        self.assertTrue(p.js("!!_ps.chart && _ps.chart.data.datasets.length > 0"))
        # Hrvatska narodna stranka joins HNS (PARTY_JOINED_OLD_NAMES): one chip, no old-name line.
        p.js("loadPartyStrength('vijeca')")
        p.wait("!!document.querySelector('[data-ps-id=\"45\"]')")
        self.assertFalse(p.js("!!document.querySelector('[data-ps-id^=\"45:\"], [data-ps-id^=\"245:\"]')"))
        self.assertNoErrors(p)


class MyArea(BrowserTestCase):
    """Prema lokaciji, "Moje područje": several places added up."""

    def pick(self, p, county_prefix, town=None):
        p.js("""([prefix]) => { const c = [...selCounty.options].find(o => o.text.startsWith(prefix));
                                selCounty.value = c.value; selCounty.dispatchEvent(new Event('change')); }""", [county_prefix])
        if town:
            p.wait(f"[...selMunicipality.options].some(o => o.text === '{town}')")
            p.js("""([t]) => { const m = [...selMunicipality.options].find(o => o.text === t);
                               selMunicipality.value = m.value; selMunicipality.dispatchEvent(new Event('change')); }""", [town])
        p.js("document.getElementById('btnAddArea').click()")

    def test_build_and_show_an_area(self):
        p = self.open('/prema-lokaciji')
        p.wait("selCounty.options.length > 1")
        for town in ('SPLIT', 'KLIS', 'SOLIN'):
            self.pick(p, 'SPLITSKO', town)
        p.js("document.getElementById('btnAddArea').click()")          # the same town twice is ignored
        self.assertEqual(p.js("_area.items.map(x => x.name)"), ['SPLIT', 'KLIS', 'SOLIN'])
        p.js("document.getElementById('btnShowArea').click()")
        p.wait("document.getElementById('locationDetailName').innerText.includes('Moje područje: SPLIT, KLIS, SOLIN')"
               " && document.getElementById('locationDetailResults').innerText.length > 500", timeout=60000)
        # removing a chip
        p.js("document.querySelector('[data-area-remove=\"1\"]').click()")
        self.assertEqual(p.js("_area.items.map(x => x.name)"), ['SPLIT', 'SOLIN'])
        self.assertNoErrors(p)

    def test_area_link(self):
        p = self.open('/prema-lokaciji#podrucje=m:439;c:17')
        p.wait("document.getElementById('locationDetailName').innerText.includes('Moje područje: KLIS')", timeout=60000)
        self.assertEqual(p.js("_area.items.map(x => x.type + x.id)"), ['m439', 'c17'])
        self.assertNoErrors(p)


class Simulators(BrowserTestCase):
    def test_sabor_prediction_with_real_results_gives_real_seats(self):
        p = self.open('/rezultati-koalicije-sabor')
        mismatches = p.js("""async () => {
            await initPrediction();
            const out = {};
            for (const y of PRED_YEARS) {
                await loadPredictionYear(y);
                const s = predictionSeats(predictedDistricts());
                const o = await fetch('/api/national/sabor-seats/' + y).then(r => r.json());
                const total = Object.values(s).reduce((a, b) => a + b, 0);
                const bad = _saPred.groups.filter(g => (s[g.key] || 0) !== ((o.parties.find(x => x.name === g.key) || {}).seats || 0))
                                          .map(g => g.label);
                if (bad.length || total !== o.total_seats) out[y] = { bad, total, official: o.total_seats };
            }
            return out;
        }""")
        self.assertEqual(mismatches, {})
        self.assertNoErrors(p)

    def test_prediction_link_restores(self):
        p = self.open('/rezultati-koalicije-sabor#predikcija=2024;HDZ:30;SDP:30;MO%C5%BDEMO!:12;k:SDP,MO%C5%BDEMO!,manjine')
        p.wait("document.getElementById('predMajority').innerText.includes('73 od 151')", timeout=60000)
        self.assertNoErrors(p)

    def test_rules_with_real_rules_give_real_seats(self):
        """Što ako?: the real rules (D'Hondt, 10 districts, 5 % per district)
        must give every year's official seats, party by party."""
        p = self.open('/rezultati-koalicije-sabor')
        mismatches = p.js("""async () => {
            const out = {};
            for (const y of SR_YEARS) {
                const raw = await fetch('/api/national/sabor-raw/' + y).then(r => r.json());
                const o = await fetch('/api/national/sabor-seats/' + y).then(r => r.json());
                const s = srSeats(raw, SR_REAL).seats;
                const bad = o.parties.filter(x => x.name !== 'NACIONALNE MANJINE' && (s[x.name] || 0) !== x.seats).map(x => x.name);
                const total = Object.values(s).reduce((a, b) => a + b, 0);
                if (bad.length || total !== o.parties.reduce((a, x) => a + x.seats, 0)) out[y] = { bad, total };
            }
            return out;
        }""")
        self.assertEqual(mismatches, {})
        self.assertNoErrors(p)

    def test_rules_link_restores(self):
        # 2024, one district, Sainte-Laguë, 3 % nationally: HDZ 57, DP 16 -> 73.
        p = self.open('/rezultati-koalicije-sabor#pravila=2024;m:sl;j:1;p:3;o:d;k:HDZ,DP')
        p.wait("document.getElementById('srSummary').innerText.includes('73 od 151')", timeout=60000)
        self.assertTrue(p.js("document.getElementById('srSingle').checked && document.getElementById('srSl').checked"))
        self.assertNoErrors(p)

    def test_runoff_simulator(self):
        p = self.open('/predsjednicki-izbori')
        p.js("document.querySelector('[data-bs-target=\"#rsCollapse\"]').click()")
        p.wait("document.getElementById('rsResult').innerText.includes('Stvarni drugi krug')")
        # Everyone eliminated stays home: the finalists keep only their round-1 shares.
        share = p.js("""() => { _rs.others.forEach(o => { o.stay = 100; }); updateRunoff();
                               const [a, b] = _rs.finalists; return Math.round(a.votes / (a.votes + b.votes) * 1000) / 10; }""")
        self.assertIn(f"{share:.1f}".replace('.', ','), p.js("document.getElementById('rsResult').innerText"))
        self.assertNoErrors(p)

    def test_runoff_link_restores(self):
        p = self.open('/predsjednicki-izbori#drugi-krug=2019;o=80:20,70:0;f=0:5')
        p.wait("_rs.year === 2019 && _rs.others[0].toB === 80 && _rs.finalStay[1] === 5", timeout=60000)
        self.assertNoErrors(p)


if __name__ == '__main__':
    unittest.main()
