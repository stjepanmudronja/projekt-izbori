"""Regression checks against the live `projekt_izbori` database.

Read-only: they query the database and the Flask app's own endpoints (through
Flask's test client, no server needed) and compare the result with figures
already verified against the published results — the numbers are the ones
docs/ records per importer. A failure after an import, a merge/split
command or a code change means something moved that should not have.

Run from the project root, with the virtualenv active:

    python -m unittest discover -s tests -t . -v

or a single group:  python -m unittest tests.test_data.SaborSeats -v
"""
import json
import re
import unittest
from pathlib import Path

from app import app, db

ROOT = Path(__file__).resolve().parent.parent


def setUpModule():
    global client, ctx
    ctx = app.app_context()
    ctx.push()
    client = app.test_client()
    try:
        db.session.execute(db.text('select 1'))
    except Exception as exc:                  # no database, no point going on
        raise unittest.SkipTest(f'database projekt_izbori not reachable: {exc}')


def tearDownModule():
    ctx.pop()


def get(url):
    res = client.get(url)
    assert res.status_code == 200, f'{url} -> {res.status_code}'
    return res.get_json()


def scalar(sql, **kw):
    return db.session.execute(db.text(sql), kw).scalar()


class SaborSeats(unittest.TestCase):
    """Seat totals and the published distribution per Sabor (Zastupnički dom)."""

    def seats(self, year):
        d = get(f'/api/national/sabor-seats/{year}')
        return d, sorted((p['seats'] for p in d['parties']), reverse=True)

    def test_house_size_per_year(self):
        # 152 in 2003 (4 diaspora seats), 153 in 2007 (5), 151 otherwise.
        for year, size in {2003: 152, 2007: 153, 2011: 151, 2015: 151,
                           2016: 151, 2020: 151, 2024: 151}.items():
            with self.subTest(year=year):
                d, seats = self.seats(year)
                self.assertEqual(d['total_seats'], size)
                self.assertEqual(sum(seats), size)

    def test_2000_allocates_districts_i_to_x_only(self):
        # Districts XI and XII were never supplied: 140 of 151 seats.
        d, seats = self.seats(2000)
        self.assertEqual(d['total_seats'], 151)
        self.assertEqual(sum(seats), 140)

    def test_published_distributions(self):
        expected = {
            2011: [80, 47, 8, 6, 6, 2, 1, 1],
            2015: [59, 56, 19],
            2016: [61, 54, 13],
            2020: [66, 41, 16],
            2024: [61, 42, 14, 11, 10],
        }
        for year, top in expected.items():
            with self.subTest(year=year):
                self.assertEqual(self.seats(year)[1][:len(top)], top)
        self.assertEqual(self.seats(2003)[1][0], 66)        # HDZ 2003
        self.assertEqual(self.seats(2007)[1][:2], [66, 56])  # HDZ, SDP 2007

    def test_rosters_hold_one_member_per_seat(self):
        for year, size in {2003: 152, 2007: 153, 2011: 151}.items():
            with self.subTest(year=year):
                self.assertEqual(len(get(f'/api/national/sabor-seats/{year}')['members']), size)


class EarlierChambers(unittest.TestCase):
    """1990-1997: seats are stated in the reports, not allocated."""

    def check(self, url, total, top, key='total_seats'):
        d = get(url)
        seats = sorted((p['seats'] for p in d['parties']), reverse=True)
        self.assertEqual(d[key], total)
        self.assertEqual(sum(seats), total)
        self.assertEqual(seats[:len(top)], top)

    def test_sabor_1992(self):
        self.check('/api/national/sabor-1992', 138, [85, 14, 11, 6, 6, 5])

    def test_sabor_1995(self):
        self.check('/api/national/sabor-1995', 127, [75])

    def test_zupanijski_dom(self):
        self.check('/api/national/zupanijski-dom/1993', 63, [37, 18, 5, 3], key='elected_seats')
        self.check('/api/national/zupanijski-dom/1997', 63, [42], key='elected_seats')

    def test_1990_chambers(self):
        self.check('/api/national/sabor-1990/dpv/1990', 80, [55, 17, 3, 2, 1, 1])
        self.check('/api/national/sabor-1990/vo/1990', 115, [70, 33])
        self.check('/api/national/sabor-1990/vur/1990', 156, [83, 42])


class Totals(unittest.TestCase):
    """Electorate and vote totals that reconcile exactly with the reports."""

    def turnout(self, slug, year, rnd=1):
        return db.session.execute(db.text("""
            select sum(t.registered_voters), sum(t.ballots_cast)
            from elections_turnoutdata t
            join elections_electionround er on er.id = t.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug = :slug and e.year = :year and er.round_number = :rnd"""),
            dict(slug=slug, year=year, rnd=rnd)).one()

    def test_sabor_registered_voters(self):
        self.assertEqual(self.turnout('sabor', 2003)[0], 4087553)
        self.assertEqual(tuple(self.turnout('sabor', 1995)), (4033072, 2609429))

    def test_presidential_national_summaries(self):
        self.assertEqual(self.turnout('presidential', 1992)[0], 3575032)
        self.assertEqual(self.turnout('presidential', 1997)[0], 4061479)

    def test_zupanijski_dom_electorate(self):
        self.assertEqual(tuple(self.turnout('sabor_zupanijski', 1993)), (3580396, 2303782))
        self.assertEqual(self.turnout('sabor_zupanijski', 1997)[0], 3664693)

    def test_sabor_1992_national_list(self):
        # The 17 lists sum to cast - invalid = 2,631,535 (district 65 = the list).
        total = scalar("""
            select sum(lr.votes) from elections_listresult lr
            join elections_electorallist el on el.id = lr.electoral_list_id
            join elections_electoraldistrict ed on ed.id = el.district_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug = 'sabor' and e.year = 1992 and ed.number = 65""")
        self.assertEqual(total, 2631535)


class Presidents(unittest.TestCase):
    def test_every_election_has_one_winner(self):
        pres = get('/api/home')['presidential']
        years = [e['year'] for e in pres['elections']]
        self.assertEqual(sorted(years), [1992, 1997, 2000, 2005, 2009, 2014, 2019, 2024])
        e2024 = next(e for e in pres['elections'] if e['year'] == 2024)
        self.assertEqual(e2024['winner']['name'], 'ZORAN MILANOVIĆ')
        self.assertAlmostEqual(e2024['winner']['share'], 74.68, places=2)

    def test_home_cards_have_a_career_for_every_president(self):
        pres = get('/api/home')['presidential']
        for e in pres['elections']:
            with self.subTest(year=e['year']):
                self.assertTrue(pres['careers'].get(str(e['winner']['person_id'])))


class PartyStrength(unittest.TestCase):
    """Snaga stranaka against the published national shares."""

    @classmethod
    def setUpClass(cls):
        d = get('/api/analytics/party-strength?kind=sabor')
        cls.by = {p['short_name'] or p['name']: {pt['year']: pt['share'] for pt in p['points']}
                  for p in d['parties']}

    def test_published_shares(self):
        self.assertEqual(self.by['HDZ'][1992], 44.71)
        self.assertEqual(self.by['HDZ'][1995], 45.23)
        self.assertEqual(self.by['HDZ'][2003], 33.92)
        self.assertEqual(self.by['HDZ'][2007], 36.62)
        self.assertEqual(self.by['SDP'][2007], 31.33)
        self.assertEqual(self.by['SDP'][2011], 40.72)
        self.assertEqual(self.by['HSP'][1995], 5.01)

    def test_renamed_registration_is_another_party(self):
        # "SDP - Stranka demokratskih promjena" (1992, register no. 70) is not
        # today's SDP (no. 88): a name change makes a different party.
        self.assertNotIn(1992, self.by['SDP'])
        self.assertIn(1992, self.by['SOCIJALDEMOKRATSKA PARTIJA HRVATSKE--STRANKA DEMOKRATSKIH PROMJENA'])

    def test_every_kind_answers(self):
        for kind in ('sabor', 'eu', 'vijeca', 'skupstine', 'sve'):
            with self.subTest(kind=kind):
                self.assertTrue(get(f'/api/analytics/party-strength?kind={kind}')['parties'])


class PartyNames(unittest.TestCase):
    """Party linking: a name change is another party (the data's owner's
    rule), and an abbreviation alone never joins two different parties."""

    @classmethod
    def setUpClass(cls):
        from webapp.parties import _party_links, _party_link_tables
        from webapp.models import RegisteredParty
        _party_links()
        regs = {p.registry_number: p.id for p in RegisteredParty.query.all()}
        cls.printed = staticmethod(lambda reg: {name.upper() for (name, _y) in _party_link_tables()[1].get(regs[reg], {})})
        cls.lines = {}                            # line id -> years with a point, Sabor and councils together
        for kind in ('sabor', 'vijeca'):
            for p in get(f'/api/analytics/party-strength?kind={kind}')['parties']:
                cls.lines.setdefault(p['id'], set()).update(pt['year'] for pt in p['points'])

    def test_shared_abbreviation_is_not_one_party(self):
        self.assertFalse(any('SAVEZ ZA PROMJENE' in n for n in self.printed(231)))     # Stranka penzionera, SP
        self.assertFalse(any('PRAVAŠI' in n for n in self.printed(150)))               # Hrvatski proljećari, HP
        self.assertFalse(any('DEMOKRATSKA AKCIJA' in n for n in self.printed(54)))     # Dalmatinska akcija, DA
        self.assertFalse(any('1861' in n for n in self.printed(19)))                   # HSP-1861 is not HSP

    def test_hyphenated_abbreviation(self):
        # "HRVATSKA STRANKA PRAVA - 1861 - HSP-1861" (2000) is HSP-1861.
        self.assertIn('HRVATSKA STRANKA PRAVA - 1861 - HSP-1861', self.printed(97))

    def test_joined_old_names(self):
        # The data's owner joins these old names to today's line (PARTY_JOINED_OLD_NAMES).
        self.assertTrue({1992, 2007} <= self.lines['45'], 'Hrvatska narodna stranka is HNS')
        self.assertTrue({2016, 2024} <= self.lines['245'], 'Most nezavisnih lista is MOST')
        self.assertIn(2020, self.lines['362'], 'Domovinski pokret Miroslava Škore is DP')
        self.assertFalse({k for k in self.lines if k.startswith(('45:', '245:', '362:'))})

    def test_party_page_says_which_name(self):
        ran = {h['year']: h['ran_as'] for h in get('/api/stranke/45')['history'] if h['led_lists']}
        self.assertEqual(ran[1992], 'Hrvatska narodna stranka')
        self.assertIsNone(ran[2009])


class MapSwing(unittest.TestCase):
    """Karta općina, "Promjena": one party's change between two elections."""

    def swing(self, **kw):
        q = '&'.join(f'{k}={v}' for k, v in kw.items())
        return get(f'/api/map/swing?{q}')

    def test_national_change(self):
        d = self.swing(kind='sabor', year=2024, base_kind='sabor', base_year=2020, party='HDZ')
        self.assertEqual((d['national']['base'], d['national']['value']), (36.8, 33.52))
        self.assertEqual(d['gained'] + d['lost'] + sum(1 for m in d['munis'].values() if m['change'] == 0),
                         len(d['munis']))

    def test_joined_rename_compares(self):
        # PARTY_JOINED_OLD_NAMES: 2020's "Domovinski pokret Miroslava Škore" is
        # 2024's DP (the data's owner), so DP has a 2020 to compare with.
        d = self.swing(kind='sabor', year=2024, base_kind='sabor', base_year=2020, party='DP')
        self.assertEqual((d['national']['base'], d['national']['value']), (10.95, 9.71))

    def test_same_candidate_across_runoffs(self):
        d = self.swing(kind='predsjednicki', year=2024, round=2, base_kind='predsjednicki',
                       base_year=2019, base_round=2, party='ZORAN MILANOVIĆ')
        self.assertEqual((d['national']['base'], d['national']['value']), (53.75, 75.26))

    def test_bad_input(self):
        self.assertEqual(client.get('/api/map/swing?kind=sabor&year=2024&base_kind=sabor&base_year=2020&party=XX').status_code, 404)
        self.assertEqual(client.get('/api/map/swing?kind=sabor&year=2099&base_kind=sabor&base_year=2020').status_code, 404)
        self.assertEqual(client.get('/api/map/swing?kind=nema&year=2024&base_kind=sabor&base_year=2020').status_code, 400)


class CacheClearing(unittest.TestCase):
    """New data empties the caches by itself: no restart after an import."""

    def test_every_module_cache_is_registered(self):
        """A module-level dict a view keeps results in must be data_cache(...),
        or it would keep serving the data from before an import."""
        unregistered = []
        for path in sorted((ROOT / 'webapp').glob('*.py')):
            if path.name == 'core.py':            # the registry itself
                continue
            for n, line in enumerate(path.read_text().splitlines(), 1):
                if re.match(r'_\w*(CACHE|cache|_UNITS)\w* = ', line) and 'data_cache(' not in line:
                    unregistered.append(f'{path.name}:{n}: {line.strip()}')
        self.assertEqual(unregistered, [])

    def test_a_write_clears_everything_once(self):
        from webapp import core
        versions = iter([100, 100, 101, 101])
        hooks, ran = core._AFTER_CLEAR[:], []
        cache = core.data_cache({'x': 1})
        original = core.data_version
        core.data_version = lambda: next(versions)
        core._AFTER_CLEAR[:] = [lambda: ran.append(1)]   # not the real warm-up
        core._data_check['version'] = None
        try:
            self.assertFalse(core.check_data_changed(force=True))   # first look: the mark
            self.assertFalse(core.check_data_changed(force=True))   # unchanged
            self.assertEqual(cache, {'x': 1})
            self.assertTrue(core.check_data_changed(force=True))    # a write
            self.assertEqual((cache, ran), ({}, [1]))
            cache['x'] = 2
            self.assertFalse(core.check_data_changed(force=True))   # nothing new
            self.assertEqual(cache, {'x': 2})
        finally:
            core.data_version = original
            core._AFTER_CLEAR[:] = hooks
            core._DATA_CACHES.remove(cache.clear)
            core._data_check['version'] = None

    def test_static_cache_is_registered(self):
        from webapp import core
        from webapp.sabor import sabor_seats
        self.assertIn(sabor_seats.cache.clear, core._DATA_CACHES)

    def test_data_version_reads(self):
        from webapp.core import data_version
        with app.app_context():
            self.assertGreaterEqual(data_version(), 0)


class WomenInPolitics(unittest.TestCase):
    """Žene u politici: gender from first names, and the published shares."""

    @classmethod
    def setUpClass(cls):
        cls.data = get('/api/analytics/women')
        cls.by = {(e['kind'], e['year']): e for e in cls.data['elections']}

    def test_name_rules(self):
        from webapp.women import name_gender
        for name, g in [('IVAN', 'M'), ('MARIJA', 'F'), ('Ana-Marija', 'F'), ('LUKA', 'M'), ('NIKOLA', 'M'),
                        ('IVICA', 'M'), ('KATICA', 'F'), ('INES', 'F'), ('NIVES', 'F'), ('KARMEN', 'F'),
                        ('SAŠA', None), ('ANDREA', None), ('I', None), ('', None)]:
            with self.subTest(name=name):
                self.assertEqual(name_gender(name), g)

    def test_few_unknown(self):
        p = self.data['people']
        self.assertLess(p['unknown'] / p['total'], 0.01)

    def test_published_shares(self):
        """Sabor as elected 2003 (27 of 152, ~18 %) and 2020 (34 of 151 as elected —
        a count of 35 includes a later substitute; it matched here only while
        Peđa Grbin was read as a woman);
        Croatia's first woman president in 2014; EU 2014 six of eleven."""
        self.assertEqual(self.by[('sabor', 2003)]['elected']['f'], 27)
        self.assertEqual(self.by[('sabor', 2020)]['elected']['f'], 34)
        self.assertEqual(self.by[('predsjednicki', 2014)]['elected'], {'f': 1, 'm': 0, 'u': 0})
        self.assertEqual(self.by[('eu', 2014)]['elected']['f'], 6)
        self.assertIsNone(self.by[('sabor', 2011)]['candidates'])      # only district XII is published

    def test_parties_add_up(self):
        """Every seat of a list election belongs to one party row."""
        for year, seats in ((2015, 151), (2016, 151), (2020, 151), (2024, 151)):
            rows = self.data['parties'][f'sabor-{year}']
            total = sum(r['elected']['f'] + r['elected']['m'] + r['elected']['u'] for r in rows)
            with self.subTest(year=year):
                self.assertEqual(total, seats)
                self.assertEqual(sum(r['elected']['f'] for r in rows), self.by[('sabor', year)]['elected']['f'])


    def test_offices_and_counties_add_up(self):
        """Executives by office add up to the local row; counties to the country,
        less Zagreb's župan-less count (Grad Zagreb's gradonačelnik is its race)."""
        for year in (2009, 2013, 2017, 2021, 2025):
            offices = self.data['by_office'][str(year)]
            counties = self.data['by_county'][str(year)]
            local = self.by[('lokalni', year)]['elected']
            with self.subTest(year=year):
                self.assertEqual(sum(o['elected']['f'] for o in offices.values()), local['f'])
                self.assertEqual(len(counties), 21)
                self.assertEqual(sum(sum(c['elected'].values()) for c in counties.values()),
                                 sum(sum(o['elected'].values()) for o in offices.values()))
        self.assertEqual(self.data['by_office']['2025']['zupanija']['elected']['f'], 3)

    def test_list_positions_and_leaders(self):
        """Place on the list: buckets add up to the party rows (Sabor 2024, every
        seat but the minorities'); list leaders exist for 2001-2009 only."""
        rows = self.data['by_position']['sabor-2024']
        self.assertEqual([r['bucket'] for r in rows], ['1', '2-3', '4+'])
        won = sum(sum(r['elected'].values()) for r in rows)
        self.assertEqual(won, 151 - 8)
        self.assertLess(rows[0]['candidates']['f'] / sum(rows[0]['candidates'].values()),
                        rows[2]['candidates']['f'] / sum(rows[2]['candidates'].values()))
        self.assertEqual(sorted({l['year'] for l in self.data['leaders']}), [2001, 2005, 2009])
        for l in self.data['leaders']:
            with self.subTest(year=l['year'], body=l['body']):
                self.assertLessEqual(sum(l['first'].values()), sum(l['all'].values()))


class Incumbency(unittest.TestCase):
    """Ponovni izbor: what happened to each place's last winner."""

    @classmethod
    def setUpClass(cls):
        cls.data = get('/api/analytics/incumbency')

    def test_every_place_accounted_for(self):
        self.assertEqual(self.data['years'], [2009, 2013, 2017, 2021, 2025])
        for y in self.data['per_year']:
            for kind, c in y['by_kind'].items():
                with self.subTest(year=y['year'], kind=kind):
                    self.assertEqual(c['won'] + c['lost'] + c['did_not_run'], c['races'])
            self.assertEqual(y['by_kind']['sve']['races'], 576)          # 556 towns + 20 counties

    def test_lists_match_counts(self):
        terms = self.data['terms']['by_kind']['sve']
        self.assertEqual(sum(terms.values()), 576)
        self.assertEqual(len(self.data['long_serving']), terms['5'])
        for y in self.data['per_year']:
            self.assertEqual(len(self.data['defeated'][str(y['year'])]), y['by_kind']['sve']['lost'])

    def test_known_races(self):
        """Zagreb 2021: Bandić, the 2017 winner, had died - not a defeat; Korčula
        2025: the sitting gradonačelnica lost the runoff 49.9 : 50.1."""
        names = lambda y: {d['name']: d for d in self.data['defeated'][y]}
        self.assertNotIn('GRAD ZAGREB', names('2021'))
        k = names('2025')['KORČULA']
        self.assertEqual((k['incumbent']['share'], k['winner']['share'], k['round']), (49.9, 50.1, 2))


    def test_counties_add_up_to_the_country(self):
        d = self.data
        self.assertEqual(len(d['counties']), 21)
        for row in d['per_year']:
            per = d['by_county'][str(row['year'])]
            for kind, total in row['by_kind'].items():
                with self.subTest(year=row['year'], kind=kind):
                    for k in ('races', 'won', 'lost', 'did_not_run'):
                        self.assertEqual(sum(c.get(kind, {}).get(k, 0) for c in per.values()), total[k])

    def test_close_calls(self):
        d = self.data
        for y, rows in d['close'].items():
            margins = [r['margin'] for r in rows]
            self.assertEqual(margins, sorted(margins))
            self.assertTrue(all(0 <= m < d['close_margin'] for m in margins))
            self.assertTrue(all(r['votes_ahead'] > 0 and r['county'] for r in rows))
        # Varaždinska 2025: Stričak kept the county by 18 votes in the runoff.
        top = d['close']['2025'][0]
        self.assertEqual((top['name'], top['incumbent']['name'], top['votes_ahead'], top['round']),
                         ('VARAŽDINSKA ŽUPANIJA', 'ANĐELKO STRIČAK', 18, 2))

    def test_places_match_the_counts(self):
        """The map's outcome per općina/grad adds up to the counts per kind."""
        for row in self.data['per_year']:
            places = get(f"/api/analytics/incumbency/places/{row['year']}")['munis']
            c = {k: row['by_kind'][k] for k in ('opcina', 'grad')}
            with self.subTest(year=row['year']):
                self.assertEqual(len(places), c['opcina']['races'] + c['grad']['races'])
                outcomes = [p['o'] for p in places.values()]
                self.assertEqual(outcomes.count('won1') + outcomes.count('won2'), c['opcina']['won'] + c['grad']['won'])
                self.assertEqual(outcomes.count('won1'), c['opcina']['won_first_round'] + c['grad']['won_first_round'])
                self.assertEqual(outcomes.count('lost'), c['opcina']['lost'] + c['grad']['lost'])
                self.assertEqual(outcomes.count('open'), c['opcina']['did_not_run'] + c['grad']['did_not_run'])
        self.assertNotIn('munis', self.data)        # kept off the page's own payload


class People(unittest.TestCase):
    """Person rows: curated splits hold, no party codes left in names."""

    def test_no_two_unlabelled_rows_share_a_name(self):
        dup = scalar("""select count(*) from (select normalized_name from elections_person
                        group by normalized_name, disambiguation having count(*) > 1) x""")
        self.assertEqual(dup, 0)

    def test_no_party_code_fused_into_a_name(self):
        # 1993 OCR once stored "IVAN STANEK HDZ"; split_fused_party fixed it.
        n = scalar(r"""select count(*) from elections_person
                       where normalized_name ~ ' (HDZ|SDP|HSS|HSLS|HSP|HNS|IDS)$'""")
        self.assertEqual(n, 0)

    def test_curated_namesakes_stay_split(self):
        for name, label in [('SANDRA PERKOVIC', 'Ližnjan, 1997.'), ('FRANJO TUDMAN', 'Luka, 1997.')]:
            with self.subTest(name=name):
                self.assertEqual(scalar("""select count(*) from elections_person
                                           where normalized_name = :n and disambiguation = :l""",
                                        n=name, l=label), 1)

    def test_home_public_figures_resolve(self):
        figures = get('/api/home')['public_figures']
        from app import HOME_PUBLIC_FIGURES
        self.assertEqual(len(figures), len(HOME_PUBLIC_FIGURES))


class Pages(unittest.TestCase):
    """Every page and the endpoints behind them answer."""

    def test_spa_routes_serve_the_page(self):
        for path in ('/', '/politicar', '/prema-lokaciji', '/stranke', '/stranke/8-hdz', '/mjesto/439-klis',
                     '/predsjednicki-izbori', '/eu-parlamentarni-izbori', '/lokalni-izbori',
                     '/rezultati-koalicije-sabor', '/zupanijski-dom', '/izlaznost', '/karta', '/snaga-stranaka', '/zene-u-politici', '/ponovni-izbor'):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 200)

    def test_api_smoke(self):
        get('/api/counties')
        self.assertTrue(get('/api/person/3780')['results'])         # Franjo Tuđman
        self.assertTrue(get('/api/stranke/8')['history'])           # HDZ
        self.assertGreater(len(get('/api/stranke')), 400)
        self.assertTrue(get('/api/map/elections'))

    def test_sidebar_modules_have_panels_and_routes(self):
        html = (ROOT / 'templates' / 'index.html').read_text(encoding='utf-8')
        core_js = (ROOT / 'static' / 'js' / 'core.js').read_text(encoding='utf-8')
        nav = html[html.index('<nav'):html.index('</nav>')]
        slugs = dict(re.findall(r"'([\w-]+)':\s*'([\w-]*)',", core_js[core_js.index('const MODULE_SLUGS'):]
                                .split('};', 1)[0]))
        from app import SPA_ROUTES
        for mod in re.findall(r'data-module="([\w-]+)"', nav):
            with self.subTest(module=mod):
                self.assertIn(f'id="module-{mod}"', html)
                if slugs.get(mod):
                    self.assertIn(slugs[mod], SPA_ROUTES)


class PartySwitchers(unittest.TestCase):
    """Prelasci između stranaka: moves between lists that share no party."""

    @classmethod
    def setUpClass(cls):
        cls.data = get('/api/analytics/switchers')
        cls.by_name = {p['name']: p for p in cls.data['people']}
        cls.label = lambda self, k: self.data['parties'][str(k)]['label']

    def path(self, name):
        return [(e['year'], self.label(e['parties'][0])) for e in self.by_name[name]['path']]

    def test_every_move_is_a_change_of_leader(self):
        """Each move: neither list's leader stood on the other list; local
        races on the candidate's own independent list are skipped."""
        from webapp.switchers import party_moves
        for p in self.data['people']:
            self.assertTrue(p['moves'])
            self.assertEqual(party_moves(p['path']), p['moves'], p['name'])
            for m in p['moves']:
                self.assertNotEqual(m['from'], m['to'])

    def test_renames_are_not_moves(self):
        """SKH-SDP -> SDP, Most nezavisnih lista -> MOST, DP Miroslava Škore -> DP;
        no move is between two names that read the same."""
        for p in self.data['people']:
            for m in p['moves']:
                pair = {self.label(m['from']), self.label(m['to'])}
                self.assertNotEqual(len(pair), 1, p['name'])
        # Penava: HDZ (Vukovar 2013/2017, Sabor 2016), DP from 2020, his own list in
        # Vukovar 2021 in between — one move, not three.
        self.assertEqual([(m['year'], self.label(m['to'])) for m in self.by_name['Ivan Penava']['moves']], [(2020, 'DP')])

    def test_known_moves(self):
        self.assertIn((2016, 'Nezavisni'), self.path('Željko Glasnović'))
        # NPS on IDS's EU list 2024 and with SDP for župan 2025: no move after 2024.
        self.assertEqual([(m['year'], self.label(m['to'])) for m in self.by_name['Matija Posavec']['moves']],
                         [(2020, 'SDP'), (2024, 'NPS')])
        # Local races: nominators count; a mayor on his own list in between is no move.
        self.assertEqual([(m['year'], self.label(m['to'])) for m in self.by_name['Zlatko Hasanbegović']['moves']][:1],
                         [(2019, 'NHR')])   # Neovisni za Hrvatsku
        # A coalition partner standing on its own list has not moved (HSLS on HDZ's 2016 list).
        self.assertNotIn('Darinko Kosor', {p['name'] for p in self.data['people'] if p['elected']})
        # A partner whose party changed coalitions has not moved: HSS with HDZ
        # in 2015, with SDP in 2016, and these were HSS's local candidates.
        moves = lambda n: [(m['year'], self.label(m['from']), self.label(m['to'])) for m in self.by_name.get(n, {'moves': []})['moves']]
        for name in ('Stjepan Kožić', 'Ana-Marija Petin', 'Davor Vlaović', 'Željko Lenart'):
            with self.subTest(name=name):
                self.assertNotIn((2016, 'HDZ', 'SDP'), moves(name))
        # ... but leading a big coalition list (IDS, EU 2024) does not make a party one's own.
        self.assertIn((2024, 'SDP', 'Socijaldemokrati'), moves('Domagoj Hajduković'))

    def test_elected_by_default_is_most_of_the_moves(self):
        elected = [p for p in self.data['people'] if p['elected']]
        self.assertGreater(len(elected), 100)
        self.assertLess(len(elected), len(self.data['people']))


class LocalNominators(unittest.TestCase):
    """Who nominated each executive candidate (set_local_nominators)."""

    def nominators(self, year, slug, person):
        return [r[0] for r in db.session.execute(db.text("""
            select pa.name from elections_candidacy c
            join elections_person p on p.id = c.person_id
            join elections_electorallist el on el.id = c.electoral_list_id
            join elections_electorallist_parties lp on lp.electorallist_id = el.id
            join elections_party pa on pa.id = lp.party_id
            join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
            join elections_election e on e.id = er.election_id and e.year = :y
            join elections_electiontype et on et.id = e.election_type_id and et.slug = :slug
            where p.normalized_name = :n order by lp.id"""), {'y': year, 'slug': slug, 'n': person})]

    def test_every_executive_candidate_has_nominators(self):
        with app.app_context():
            rows = db.session.execute(db.text("""
                select e.year, count(distinct el.id), count(distinct lp.electorallist_id)
                from elections_electorallist el
                join elections_electionround er on er.id = el.election_round_id
                join elections_election e on e.id = er.election_id
                join elections_electiontype et on et.id = e.election_type_id
                left join elections_electorallist_parties lp on lp.electorallist_id = el.id
                where et.slug in ('local_mayor', 'local_city_mayor', 'local_county_prefect')
                group by 1 order by 1""")).fetchall()
        for year, lists, linked in rows:
            with self.subTest(year=year):
                self.assertEqual(linked, lists)

    def test_known_nominators(self):
        with app.app_context():
            self.assertEqual(self.nominators(2025, 'local_county_prefect', 'ANDELKO STRICAK'),
                             ['HRVATSKA DEMOKRATSKA ZAJEDNICA - HDZ', 'HRVATSKA SOCIJALNO - LIBERALNA STRANKA - HSLS',
                              'STRANKA UMIROVLJENIKA SJEVER - SUS'])
            self.assertEqual(self.nominators(2009, 'local_county_prefect', 'PREDRAG STROMAR')[:2],
                             ['HRVATSKA NARODNA STRANKA - LIBERALNI DEMOKRATI - HNS', 'SOCIJALDEMOKRATSKA PARTIJA HRVATSKE - SDP'])
            self.assertEqual(self.nominators(2025, 'local_city_mayor', 'STIPO VELIC'),
                             ['HRVATSKA DEMOKRATSKA ZAJEDNICA - HDZ', 'HRVATSKA DEMOKRŠĆANSKA STRANKA - HDS',
                              'HRVATSKA STRANKA UMIROVLJENIKA - HSU'])


class Loyalty(unittest.TestCase):
    """Medalja vjernosti: the same party for the last ten years, still standing."""

    def medal(self, name):
        with app.app_context():
            pid = db.session.execute(db.text(
                "select id from elections_person where normalized_name = :n and disambiguation = ''"), {'n': name}).scalar()
        return get(f'/api/person/{pid}/loyalty')['medal']

    def test_loyal(self):
        m = self.medal('ANDREJ PLENKOVIC')
        self.assertEqual((m['kind'], m['party']['label'], m['from']), ('career', 'HDZ', 2011))
        m = self.medal('PEDA GRBIN')
        self.assertEqual((m['kind'], m['party']['label'], m['gender']), ('career', 'SDP', 'M'))

    def test_not_loyal(self):
        for name in ('JADRANKA KOSOR', 'IVAN PENAVA', 'MATIJA POSAVEC', 'VLADIMIR SISLJAGIC'):
            with self.subTest(name=name):
                self.assertIsNone(self.medal(name))

    def test_party_people(self):
        d = get('/api/stranke/88/ljudi')
        self.assertIn('Peđa Grbin', {r['name'] for r in d['loyal']})
        self.assertTrue(all(r['to'] >= 2021 and r['from'] <= 2016 for r in d['loyal']))
        # Penava left HDZ for DP in 2020; party no. 1 (SKH-SDP) reads as SDP.
        self.assertIn(('Ivan Penava', 2020, 'DP'), {(r['name'], r['year'], r['party']['label']) for r in get('/api/stranke/8/ljudi')['left']})
        self.assertEqual(get('/api/stranke/1/ljudi')['label'], 'SDP')

    def test_rule(self):
        from webapp.switchers import INDEPENDENT, loyalty_of
        ev = lambda y, *p, src='list': {'year': y, 'parties': list(p), 'source': src, 'county': None}
        rule = lambda *evs: loyalty_of(list(evs), year=2026)
        self.assertEqual(rule(ev(2011, 'A'), ev(2015, 'A', 'B'), ev(2024, 'B', 'A'))['party'], 'A')
        self.assertIsNone(rule(ev(2011, 'A'), ev(2024, 'A')))                                # two elections
        self.assertIsNone(rule(ev(2018, 'A'), ev(2021, 'A'), ev(2024, 'A')))                 # eight years to today
        self.assertIsNone(rule(ev(1995, 'A'), ev(2003, 'A'), ev(2011, 'A')))                 # loyal, but no longer standing
        self.assertIsNone(rule(ev(2009, INDEPENDENT), ev(2013, INDEPENDENT), ev(2017, INDEPENDENT)))
        # Their own local list in between neither breaks nor counts.
        self.assertEqual(rule(ev(2013, 'A', src='local'), ev(2016, 'A'), ev(2021, INDEPENDENT, src='local'),
                              ev(2024, 'A'))['elections'], 3)
        # Moved in 2003, then the same party from 2007 on: loyal "since".
        m = rule(ev(2003, 'B'), ev(2007, 'A'), ev(2011, 'A'), ev(2024, 'A'))
        self.assertEqual((m['kind'], m['from'], m['before']), ('since', 2007, 'B'))
        # Moved in 2019: not ten years yet.
        self.assertIsNone(rule(ev(2011, 'B'), ev(2015, 'B'), ev(2019, 'A'), ev(2021, 'A'), ev(2025, 'A')))


class MostLoyal(unittest.TestCase):
    """Najvjerniji: every politician's longest run with one party."""

    def test_ranking(self):
        d = get('/api/analytics/najvjerniji')
        people = d['people']
        spans = [r['to'] - r['from'] for r in people]
        self.assertEqual(spans, sorted(spans, reverse=True))
        self.assertTrue(all(r['elections'] >= d['rule']['min_elections'] for r in people))
        self.assertTrue({r['status'] for r in people} <= {'medal', 'active', 'moved', 'retired'})
        by_name = {r['name']: r for r in people}
        # Still standing for SDP: the medal; the medal list and this one agree.
        self.assertEqual((by_name['Peđa Grbin']['status'], d['parties'][str(by_name['Peđa Grbin']['party'])]['label']), ('medal', 'SDP'))
        # Every SDP run that still stands, ten years or more, is on SDP's medal list.
        sdp = {r['person_id'] for r in people if r['status'] == 'medal' and d['parties'][str(r['party'])]['label'] == 'SDP'}
        self.assertTrue(sdp and sdp <= {r['person_id'] for r in get('/api/stranke/88/ljudi')['loyal']})
        # Opačić's SDP years ended in a move to Bandić's party.
        r = by_name['Milanka Opačić']
        self.assertEqual((r['status'], r['from']), ('moved', 1992))

    def test_medal_rank(self):
        """The medal links to the holder's place on Najvjerniji, in their party."""
        with app.app_context():
            pid = db.session.execute(db.text(
                "select id from elections_person where normalized_name = 'IVAN HANZEK' and disambiguation = ''")).scalar()
        r = get(f'/api/person/{pid}/loyalty')['medal']['rank']
        # First in HDZ; overall Ivan Babić and Ivan Hren now run longer (1990 to
        # their 2025 council lists).
        self.assertEqual(r['rank'], 1)
        self.assertLessEqual(r['rank_all'], 3)
        nv = get('/api/analytics/najvjerniji')
        self.assertEqual(r['of'], sum(1 for p in nv['people'] if p['ever'] and str(p['party']) == r['party']))

    def test_longest_run(self):
        from webapp.switchers import longest_run
        ev = lambda y, *p: {'year': y, 'parties': list(p), 'source': 'list', 'county': None}
        events, i, j = longest_run([ev(1992, 'A'), ev(1995, 'A'), ev(2000, 'B'), ev(2003, 'B'), ev(2011, 'B'), ev(2015, 'C')])
        self.assertEqual((events[i]['year'], events[j]['year']), (2000, 2011))
        # A coalition list counts for every party on it: B's run (2003-2011)
        # outlasts A's (2000-2007).
        events, i, j = longest_run([ev(2000, 'A'), ev(2003, 'A', 'B'), ev(2007, 'B', 'A'), ev(2011, 'B')])
        self.assertEqual((events[i]['year'], events[j]['year']), (2003, 2011))


class Coalitions(unittest.TestCase):
    """Koalicije: which parties shared a list."""

    def test_hss_changed_partners(self):
        labels = get('/api/analytics/coalitions')['labels']
        hss = next(int(n) for n, v in labels.items() if v['label'] == 'HSS')
        d = get(f'/api/analytics/coalitions/{hss}')
        label = lambda n: d['labels'][str(n)]['label']
        cells = {label(p['registry_number']): set(p['cells']) for p in d['national']['partners']}
        self.assertIn('sabor:2015', cells['HDZ'])
        self.assertIn('sabor:2016', cells['SDP'])
        self.assertNotIn('sabor:2016', cells['HDZ'])

    def test_summary(self):
        d = get('/api/analytics/coalitions')
        label = lambda n: d['labels'][str(n)]['label']
        self.assertEqual({label(n) for n in d['pairs'][0]['parties']}, {'HNS', 'SDP'})
        e2016 = next(e for e in d['elections'] if e['key'] == 'sabor:2016')
        top = e2016['coalitions'][0]
        self.assertEqual(label(top['parties'][0]), 'SDP')
        # In the order the list's name prints them.
        self.assertEqual([label(n) for n in top['parties']], ['SDP', 'HNS', 'HSS', 'HSU'])
        self.assertAlmostEqual(top['share'], 0.335, places=2)
        # SKH-SDP (no. 1) is SDP.
        self.assertEqual(get('/api/analytics/coalitions/1')['registry_number'], 88)

    def test_executive_nominators(self):
        d = get('/api/analytics/coalitions/88')
        label = lambda n: d['labels'][str(n)]['label']
        ex = d['executive']
        self.assertEqual([e['year'] for e in ex['elections'] if e['kind'] == 'zupani'], [2009, 2013, 2017, 2021, 2025])
        hns = next(p for p in ex['partners'] if label(p['registry_number']) == 'HNS')
        self.assertGreater(hns['cells']['gradonacelnici:2013'][0], 100)
        # Every cell's "led" count is within its lists.
        self.assertTrue(all(0 <= c[1] <= c[0] for p in ex['partners'] for c in p['cells'].values()))


class TurnoutChange(unittest.TestCase):
    """Promjena izlaznosti: two elections' turnout per town or station."""

    def test_towns(self):
        d = get('/api/analytics/turnout-change?kind=sabor&year=2024&base_kind=sabor&base_year=2020&level=muni')
        nat = d['national']
        self.assertGreater(nat['places'], 550)
        self.assertAlmostEqual(nat['change'], nat['value'] - nat['base'], places=1)
        rows = d['rows']
        self.assertEqual([r['change'] for r in rows], sorted((r['change'] for r in rows), reverse=True))
        self.assertTrue(all(abs(r['rel'] - (r['change'] - nat['change'])) <= 0.11 for r in rows))
        # Zagreb's Sabor units count as Grad Zagreb, and no summary or abroad row.
        names = {r['name'] for r in rows}
        self.assertIn('GRAD ZAGREB', names)
        self.assertFalse([n for n in names if 'JEDINICA' in n or 'SAŽETAK' in n.upper()])

    def test_party_votes(self):
        d = get('/api/analytics/turnout-change?kind=sabor&year=2024&base_kind=sabor&base_year=2020&level=muni')
        labels = [p['label'] for p in d['parties']]
        self.assertEqual(labels[:2], ['HDZ', 'SDP'])
        self.assertIn('DP', labels)                       # 2020's Domovinski pokret Miroslava Škore joined
        self.assertEqual(next(p for p in d['parties'] if p['label'] == 'DP')['in'], [True, True])
        for r in d['rows'][:50]:
            self.assertEqual(len(r['pv']), len(labels))
            self.assertLessEqual(sum(r['pv']), r['tv'])
            self.assertLessEqual(sum(r['pb']), r['tb'])

    def test_joined_renamed(self):
        # PARTY_JOINED_OLD_NAMES: DP and MOST are one party each, always.
        d = get('/api/analytics/turnout-change?kind=sabor&year=2024&base_kind=sabor&base_year=2020&level=muni')
        labels = {p['label']: p for p in d['parties']}
        self.assertNotIn('DOMOVINSKI POKRET MIROSLAVA ŠKORE', labels)
        self.assertEqual(labels['DP']['in'], [True, True])
        self.assertEqual(labels['MOST']['in'], [True, True])

    def test_flips(self):
        # Where another party came first: the swing is the change in the new
        # winner's lead over the old one (Đurđevac 2024: Lacković's list to DP).
        d = get('/api/analytics/turnout-change?kind=sabor&year=2024&base_kind=sabor&base_year=2020&level=muni')
        flips = [r for r in d['rows'] if r['flip']]
        self.assertEqual(len(flips), 87)
        for r in flips:
            f = r['flip']
            self.assertNotEqual(f['from'], f['to'])
            self.assertEqual(r['wb'][0][0], f['from'])
            self.assertEqual(r['w'][0][0], f['to'])
            self.assertAlmostEqual(f['swing'], (f['after'][1] - f['after'][0]) - (f['before'][1] - f['before'][0]), delta=0.15)
            self.assertIn(f['to'], d['labels'])
        self.assertTrue(all(r['w'][0][0] == r['wb'][0][0] for r in d['rows'] if not r['flip'] and r['w'] and r['wb']))
        top = max(flips, key=lambda r: r['flip']['swing'])
        self.assertEqual((top['name'], d['labels'][top['flip']['to']]), ('ĐURĐEVAC', 'DP'))

    def test_stations(self):
        d = get('/api/analytics/turnout-change?kind=predsjednicki&year=2024&base_kind=predsjednicki&base_year=2019&level=station')
        self.assertGreater(d['national']['places'], 4000)       # 4,593: stations that stayed put
        self.assertTrue(all(0 <= r['value'] <= 100 and r['reg'] > 0 and r['base_reg'] > 0 for r in d['rows']))

    def test_volatility(self):
        d = get('/api/analytics/turnout-volatility?kind=predsjednicki')
        self.assertEqual(d['years'], sorted(d['years']))
        for r in d['rows'][:50]:
            rel = list(r['rel'].values())
            self.assertGreaterEqual(len(rel), 3)
            self.assertAlmostEqual(r['mean'], sum(rel) / len(rel), delta=0.06)
            self.assertAlmostEqual(r['span'], max(rel) - min(rel), delta=0.11)
        self.assertEqual(client.get('/api/analytics/turnout-volatility?kind=x').status_code, 400)


class MinorityBallot(unittest.TestCase):
    """Sabor 2015-2024: DIP's figures as published, the district XII voters beside them."""

    def test_dip_figures_kept(self):
        # Valid ballots equal DIP's published totals to the vote.
        published = {2015: 2225923, 2016: 1903230, 2020: 1666973, 2024: 2120779}
        rows = dict(db.session.execute(db.text("""
            select e.year, sum(t.valid_ballots) from elections_turnoutdata t
            join elections_electionround er on er.id = t.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug = 'sabor' and e.year >= 2015 group by 1""")).fetchall())
        self.assertEqual(rows, published)

    def test_minority_voters_stored(self):
        # Close to DIP's district XII totals (2015: 37,483, 2016: 37,902, 2024: 34,763; ours adds abroad).
        rows = dict(db.session.execute(db.text("""
            select e.year, sum(t.minority_cast) from elections_turnoutdata t
            join elections_electionround er on er.id = t.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug = 'sabor' and e.year >= 2003 group by 1""")).fetchall())
        for year, n in {2015: 37483, 2016: 37902, 2024: 34763}.items():
            self.assertLess(abs(rows[year] - n), 200, year)
        # 2003-2011 from the legacy importers too.
        self.assertTrue(all(rows[y] > 40000 for y in (2003, 2007, 2011)), rows)

    def test_izlaznost_switch(self):
        url = '/api/analytics/turnout?groups=sabor-2024-1&level=national'
        dip, every = get(url)['groups'][0]['rows'][0], get(url + '&minority=1')['groups'][0]['rows'][0]
        self.assertEqual(dip['valid'], 2120779)                       # DIP's, by default
        self.assertGreater(every['cast'] - dip['cast'], 30000)
        # From 2020 the general electorate leaves out the minority ballot's
        # voters; with them added (common.minority_roll) it grows by exactly them.
        self.assertEqual(every['registered'] - dip['registered'], every['cast'] - dip['cast'])

    def test_minority_voters_complete_the_roll(self):
        # Ervenik 2020 read 130 % (412 voted, 317 registered); with the 383
        # minority voters added, 700 registered, as the 690 on its 2021 local roll.
        mid = db.session.execute(db.text("select id from elections_municipality where name = 'ERVENIK'")).scalar()
        sabor = {e['year']: e for e in get(f'/api/place/{mid}')['elections'] if e['slug'] == 'sabor'}
        self.assertEqual((sabor[2020]['registered'], sabor[2020]['cast']), (700, 412))
        self.assertTrue(all(e['turnout_pct'] is not None and e['turnout_pct'] <= 100 for e in sabor.values()))

    def test_town_counts_them(self):
        mid = db.session.execute(db.text("select id from elections_municipality where name = 'MARKUŠICA'")).scalar()
        sabor = {e['year']: e for e in get(f'/api/place/{mid}')['elections'] if e['slug'] == 'sabor'}
        self.assertGreater(sabor[2024]['turnout_pct'], 25)          # 7.7 % on the general ballot alone
        self.assertGreater(sabor[2024]['minority_cast'], 250)


class HomePreferences(unittest.TestCase):
    """Početna: the most preferential votes of every election, and per year."""

    def test_all_years(self):
        p = get('/api/home')['preferences']
        sabor, eu = p['sabor'], p['eu']
        self.assertEqual(sorted(sabor['years']), ['2015', '2016', '2020', '2024'])
        self.assertEqual(sorted(eu['years']), ['2013', '2014', '2019', '2024'])
        top = sabor['items'][0]
        self.assertEqual((top['name'], top['year'], top['votes']), ('ZORAN MILANOVIĆ', 2015, 49379))
        votes = [x['votes'] for x in sabor['items']]
        self.assertEqual(votes, sorted(votes, reverse=True))
        # The overall top is the best of the years' tops.
        self.assertEqual(top['votes'], max(y[0]['votes'] for y in sabor['years'].values()))
        self.assertEqual(eu['items'][0]['name'], 'TONINO PICULA')

    def test_turnout_all_years(self):
        t = get('/api/home')['turnout']
        self.assertEqual(sorted(t['years'])[:2], ['1993', '1997'])
        self.assertIn('2025', t['years'])
        pcts = [x['pct'] for x in t['top']]
        self.assertEqual(pcts, sorted(pcts, reverse=True))
        self.assertTrue(all(x['pct'] <= 100 and x['registered'] >= 300 for x in t['top']))
        # Vodnjan 1997 was printed at 100 % (6,803 of 6,803) beside 5,079 ballots counted: no record.
        self.assertNotIn(('VODNJAN - DIGNANO', 1997), {(x['name'], x['year']) for x in t['top'] + t['years']['1997']})


class Minorities(unittest.TestCase):
    """Manjinski zastupnici: the minority seats, 1992-2024."""

    def test_winners_and_ballots(self):
        d = get('/api/analytics/manjine')
        srb = {e['year']: e for e in d['elections']['srpska']}
        won = lambda e: [c['name'] for c in e['candidates'] if c['elected']]
        self.assertEqual(won(srb[2024]), ['Milorad Pupovac', 'Anja Šimpraga', 'Dragana Jeckov'])
        self.assertEqual(won(srb[1995]), ['Milan Đukić', 'Veselin Pejnović', 'Milorad Pupovac'])
        self.assertEqual(srb[2024]['cast'], 15939)                  # DIP's district XII figure
        self.assertIsNone(srb[2024]['registered'])                 # not printed from 2020
        self.assertEqual((srb[2015]['registered'], srb[2015]['cast']), (130134, 19021))
        ita = {e['year']: e for e in d['elections']['talijanska']}
        self.assertTrue(all(won(e) == ['Furio Radin'] for e in ita.values()))
        self.assertEqual(sorted(ita), [1992, 1995, 2003, 2007, 2011, 2015, 2016, 2020, 2024])
        self.assertNotIn(1992, {e['year'] for e in d['elections']['srpska']})

    def test_places(self):
        d = get('/api/analytics/manjine/srpska/2024/mjesta')
        self.assertEqual(d['rows'][0]['name'], 'VUKOVAR')
        self.assertEqual(sum(r['votes'] for r in d['rows']), d['votes'])
        self.assertEqual(client.get('/api/analytics/manjine/x/2024/mjesta').status_code, 404)


class SaborToday(unittest.TestCase):
    """Sabor danas and Politička situacija: the roster from sabor.hr
    (sync_sabor) and the curated majority. Figures change week to week, so
    these check that the parts add up, not exact counts."""

    def test_roster_adds_up(self):
        d = get('/api/sabor-danas')
        active = [m for m in d['members'] if m['status'] == 'aktivan']
        self.assertTrue(140 <= len(active) <= 151, len(active))
        self.assertEqual(sum(c['count'] for c in d['clubs']), len(active))
        self.assertEqual(sum(d['counts'].values()), len(d['members']))
        self.assertTrue(all(m['last_name'] and re.search(r'-11-saziv(-\d+)?$', m['slug']) for m in d['members']))
        # A minority MP in two clubs counts under the other one.
        pupovac = next(m for m in d['members'] if m['slug'].startswith('pupovac-milorad'))
        self.assertEqual(pupovac['club'], 'Klub zastupnika Samostalne demokratske srpske stranke')
        self.assertIsNotNone(d['sync']['last'])
        # Every seat is held or explained: active MPs plus dormant mandates nobody holds make 151.
        self.assertEqual(len(active) + len(d['unfilled']), d['seats'])
        from webapp.sabor_now import MANDATE_NOTES
        slugs = {m['slug'] for m in d['members']}
        for slug in MANDATE_NOTES:
            self.assertIn(slug, slugs)
        # Nearly every MP is found among the politicians.
        linked = sum(1 for m in d['members'] if m['person_id'])
        self.assertGreater(linked, 0.95 * len(d['members']))

    def test_party_changes(self):
        from webapp.sabor_now import left_list
        sdp = 'lista Socijaldemokratske partije Hrvatske, Centra, Hrvatske seljačke stranke'
        self.assertIsNone(left_list('Centar', 'Centar', sdp))
        self.assertIsNone(left_list('Most', 'MOST', 'lista Mosta, Hrvatskih suverenista'))
        self.assertIsNone(left_list('Hrvatska demokratska zajednica', 'HDZ', 'lista Hrvatske demokratske zajednice, HSLS-a'))
        self.assertEqual(left_list('Hrvatska demokratska zajednica', 'HDZ', sdp), 'stranka')
        self.assertEqual(left_list('nezavisni zastupnici', 'NZ', sdp), 'nezavisni')
        self.assertIsNone(left_list('nezavisni zastupnici', 'NZ', 'kandidat grupe birača'))
        self.assertIsNone(left_list('nezavisni zastupnici', 'NZ', 'lista Bošnjaci zajedno!', 'bošnjačka'))
        moved = {m['name']: m['left_list'] for m in get('/api/politicka-situacija')['members'] if m['left_list']}
        for name in ('Nino Raspudić', 'Igor Peternel', 'Dario Zurovec', 'Boška Ban'):
            self.assertEqual(moved.get(name), 'stranka', name)

    def test_situation_curation_matches_the_roster(self):
        from webapp.sabor_now import SITUATION
        d = get('/api/politicka-situacija')
        slugs = {m['slug'] for m in d['members']}
        clubs = {m['club'] for m in d['members']}
        for slug in list(SITUATION['member_bloc']) + list(SITUATION['key_members']):
            with self.subTest(slug=slug):
                self.assertIn(slug, slugs)       # a curated MP who left would be silently ignored
        for club in SITUATION['club_bloc']:
            self.assertIn(club, clubs)
        for sc in SITUATION['scenarios']:
            for key in sc['set']:
                if key.startswith('club:'):
                    self.assertIn(key[5:], clubs)
                else:
                    self.assertIn(key, slugs)
        self.assertEqual(sum(d['blocs'].values()), d['active'])
        self.assertGreaterEqual(d['blocs']['vecina'] + d['blocs'].get('neodredeno', 0), d['majority'])


class PartyCompass(unittest.TestCase):
    """Stranački kompas: curated positions, each with its evidence."""

    def test_every_position_has_evidence(self):
        from webapp.party_compass import CHES, CHES_PARTIES, PARTIES, QUESTIONS, SOURCES
        keys = [p['key'] for p in PARTIES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len({q['key'] for q in QUESTIONS}), len(QUESTIONS))
        for name, row in CHES.items():
            self.assertEqual(len(row), len(CHES_PARTIES), name)
        for p in PARTIES:
            for text, source, _page in [p['self'], *p['points']]:
                self.assertTrue(text)
                self.assertIn(source, SOURCES, p['key'])
        for q in QUESTIONS:
            for party, (value, quote, source, _page) in q['evidence'].items():
                with self.subTest(question=q['key'], party=party):
                    self.assertIn(party, keys)
                    self.assertTrue(quote)
                    self.assertIn(source, SOURCES)
                    # A number of our own only where CHES has none.
                    rated = bool(q.get('ches')) and party in CHES_PARTIES
                    self.assertEqual(value is None, rated)
                    if value is not None:
                        self.assertIn(value, (-2, -1, 0, 1, 2))

    def test_positions_point_the_right_way(self):
        d = get('/api/stranacki-kompas')
        pos = {q['key']: {k: v['value'] for k, v in q['positions'].items()} for q in d['questions']}
        for q, agrees, disagrees in (('porezi', 'most', 'mozemo'), ('preraspodjela', 'mozemo', 'dp'), ('istospolni', 'mozemo', 'dp'),
                                     ('useljavanje', 'dp', 'mozemo'), ('manjine', 'sdss', 'dp'), ('eu', 'hdz', 'dp'),
                                     ('decentralizacija', 'ids', 'hdz'), ('rusija', 'hdz', 'mozemo'), ('klima', 'mozemo', 'dp'),
                                     ('vjera', 'most', 'centar'), ('referendum', 'most', 'hdz'), ('pobacaj', 'sdp', 'dp'),
                                     ('stanovanje', 'sdp', 'hsls'), ('zdravstvo', 'fokus', 'sdp')):
            with self.subTest(question=q):
                self.assertGreater(pos[q][agrees], 0)
                self.assertLess(pos[q][disagrees], 0)
        for q in pos.values():
            self.assertTrue(all(-2 <= v <= 2 for v in q.values()))
        self.assertNotIn('fokus', pos['pobacaj'])            # no stated position: left out, not guessed

    def test_parties_are_in_the_register(self):
        for p in get('/api/stranacki-kompas')['parties']:
            with self.subTest(party=p['key']):
                name = get(f"/api/stranke/{p['registry']}")['name']
                self.assertEqual(name.split()[0].lower()[:4], p['full'].split()[0].lower()[:4])


class Unopposed(unittest.TestCase):
    """Izbori bez protukandidata: single-candidate executive races and wards."""

    def test_counts_match_home(self):
        d = get('/api/analytics/bez-protukandidata')
        per_year = {}
        for s in d['summary']:
            per_year[s['year']] = per_year.get(s['year'], 0) + s['unopposed']
        self.assertEqual(per_year[2009], 17)                 # Početna's slider: 17 in 2009 -> 119 in 2025
        self.assertEqual(per_year[2025], 119)
        home = {r['year']: r['count'] for r in get('/api/home')['unopposed']}
        self.assertEqual(per_year, home)
        self.assertEqual(len(d['races']), sum(per_year.values()))
        self.assertTrue(all(r['incumbent'] is None for r in d['races'] if r['year'] == 2009))
        komadina = next(p for p in d['repeat'] if p['name'] == 'NEVEN KOMADINA')
        self.assertEqual(komadina['years'], [2009, 2013, 2017, 2021, 2025])

    def test_wards(self):
        d = get('/api/analytics/bez-protukandidata')
        w = {(x['year'], x['kind']): x for x in d['wards']}
        self.assertEqual((w[(1997, 'vijece')]['wards'], w[(1997, 'vijece')]['unopposed']), (2463, 204))
        self.assertEqual(len(d['ward_rows']), sum(x['unopposed'] for x in d['wards']))


class ListCandidates(unittest.TestCase):
    """Council and county assembly candidates 2021 and 2025 (import_local_candidates)."""

    def q(self, sql, **kw):
        return db.session.execute(db.text(sql), kw).fetchall()

    def test_counts(self):
        got = {y: (n, lists) for y, n, lists in self.q("""
            select e.year, count(*), count(distinct (lc.electoral_list_id, lc.county_id, lc.municipality_id))
            from elections_listcandidate lc
            join elections_electorallist el on el.id = lc.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id group by 1""")}
        self.assertEqual(got, {2021: (36456, 2462), 2025: (29112, 2060)})

    def test_lists_numbered_and_led(self):
        bad = self.q("""
            select electoral_list_id, county_id, municipality_id from elections_listcandidate
            group by 1, 2, 3 having min(position) <> 1 or max(position) <> count(*)""")
        self.assertEqual(bad, [])
        lists, led = self.q("""
            select count(*), count(*) filter (where h) from (
                select bool_or(holder) h from elections_listcandidate group by electoral_list_id, county_id, municipality_id) x""")[0]
        self.assertGreater(led / lists, 0.99)              # a leader printed a little differently is not flagged

    def test_people_linked(self):
        # Tomašević led Zagreb's Gradska skupština list in 2021 and 2025: the same
        # Person as his Sabor and mayoral candidacies.
        rows = self.q("""
            select lc.person_id, lc.position from elections_listcandidate lc
            join elections_person p on p.id = lc.person_id
            join elections_municipality m on m.id = lc.municipality_id
            where p.normalized_name = 'TOMISLAV TOMASEVIC' and p.disambiguation = '' and m.name = 'GRAD ZAGREB'""")
        self.assertEqual(len(rows), 2)
        self.assertEqual({pos for _, pos in rows}, {1})
        pid = rows[0][0]
        self.assertTrue(self.q("select 1 from elections_candidacy where person_id = :p", p=pid))
        res = [r for r in get(f'/api/person/{pid}')['results'] if r.get('list_candidate')]
        self.assertEqual(len(res), 2)
        self.assertTrue(all(r['list_holder'] and r['position'] == 1 and r['list_votes'] > 0 for r in res))
        # A namesake 46th on Bernardić's 2025 list is someone else: one list per body and year.
        self.assertEqual(self.q("""
            select p.disambiguation from elections_listcandidate lc join elections_person p on p.id = lc.person_id
            join elections_municipality m on m.id = lc.municipality_id
            where p.normalized_name = 'TOMISLAV TOMASEVIC' and m.name = 'GRAD ZAGREB' and lc.position = 46"""),
            [('vijećnik, Grad Zagreb',)])

    def test_councillors_apart_from_politicians(self):
        # The data owner's rule (December 2026): a list candidate is a politician's
        # row only where that politician ran for local executive office in the same
        # place the same year, or led a 2001-2009 list in the same county for one
        # of the list's parties; everyone else is a labelled councillor.
        bad = self.q("""
            select lc.id from elections_listcandidate lc
            join elections_person p on p.id = lc.person_id
            join elections_electorallist el on el.id = lc.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            where p.disambiguation not like 'vijećnik%'
              and not exists (
                select 1 from elections_candidacy c
                join elections_electorallist el2 on el2.id = c.electoral_list_id
                join elections_electoraldistrict ed on ed.id = el2.district_id
                join elections_election e2 on e2.id = ed.election_id
                join elections_electiontype et on et.id = e2.election_type_id
                left join elections_municipality m on m.id = ed.number
                where c.person_id = p.id and e2.year = e.year
                  and et.slug in ('local_mayor', 'local_city_mayor', 'local_county_prefect',
                                  'local_deputy_mayor', 'local_deputy_city_mayor', 'local_deputy_county_prefect')
                  and case when lc.municipality_id is not null
                           then et.slug not like '%county_prefect' and ed.number = lc.municipality_id
                           else (case when et.slug like '%county_prefect' then ed.number else m.county_id end) = lc.county_id end)
              -- or a 2001-2009 leader of a list in the same county (the party match is the importer's)
              and not exists (
                select 1 from elections_listholder h
                join elections_municipality hm on hm.id = h.municipality_id
                where h.person_id = p.id and hm.county_id = lc.county_id)""")
        # Exceptions: curated merges (merge_person_aliases) of a councillor into a politician.
        self.assertLessEqual(len(bad), 10)
        label = get('/api/search?q=dalibor tomašević')
        self.assertTrue(any(r['label'].startswith('vijećnik, ') for r in label))

    def test_one_list_per_body_and_year(self):
        bad = self.q("""
            select lc.person_id, e.year, et.slug = 'local_county_assembly' from elections_listcandidate lc
            join elections_electorallist el on el.id = lc.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            group by 1, 2, 3 having count(*) > 1""")
        self.assertEqual(bad, [])

    def test_women_table(self):
        rows = get('/api/analytics/women')['list_candidates']
        self.assertEqual({(r['year'], r['body']) for r in rows},
                         {(y, b) for y in (2021, 2025) for b in ('vijeca', 'skupstine')})
        for r in rows:
            parts = [r[b] for b in ('1', '2-3', '4+')]
            self.assertEqual(sum(sum(c.values()) for c in parts), sum(r["all"].values()))


class IncumbencyParliament(unittest.TestCase):
    """Ponovni izbor for the Sabor and the European Parliament."""

    def test_pairs_add_up(self):
        d = get('/api/analytics/incumbency/parlament')
        sabor = {p['year']: p for p in d['sabor']['pairs']}
        self.assertTrue(sabor[2000]['missing'] and sabor[2003]['missing'])   # 2000 has no names
        for p in d['sabor']['pairs'] + d['eu']['pairs']:
            if p.get('missing'):
                continue
            self.assertEqual(p['won'] + p['lost'] + p['did_not_run'] + p['not_reelected'], p['members'])
            self.assertEqual(sum(r['members'] for r in p['by_party']), p['members'])
            self.assertEqual(len(p['people']), p['members'])
            self.assertEqual(p['elected'] - p['new'], p['won'])
        self.assertEqual((sabor[2024]['members'], sabor[2024]['won']), (151, 77))
        self.assertEqual(sabor[2011]['lost'], 0)                              # no candidates before 2015
        self.assertEqual(sum(r['members'] for r in sabor[2024]['by_district']), 151)
        self.assertEqual(d['sabor']['veterans'][0]['name'], 'FURIO RADIN')
        self.assertEqual(len(d['sabor']['veterans'][0]['years']), 9)
        self.assertEqual([p['year'] for p in d['eu']['pairs']], [2014, 2019, 2024])

    def test_local_unopposed_reelections(self):
        last = get('/api/analytics/incumbency')['per_year'][-1]['by_kind']['sve']
        self.assertGreater(last['won_unopposed'], 100)
        self.assertLessEqual(last['won_unopposed'], last['won'])


class Warmup(unittest.TestCase):
    def test_every_warmed_url_answers(self):
        from webapp.home import WARM_URLS
        for url in WARM_URLS:
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 200)


class TopSearch(unittest.TestCase):
    """The top bar's search: politicians, places and parties at once."""

    def test_search(self):
        d = get('/api/search/all?q=milanovic%20zoran')
        self.assertEqual(d['people'][0]['name'], 'ZORAN MILANOVIĆ')
        d = get('/api/search/all?q=split')
        self.assertEqual(d['places'][0]['name'], 'SPLIT')
        self.assertEqual(get('/api/search/all?q=hdz')['parties'][0]['registry_number'], 8)
        # No summaries or Sabor-only Zagreb units among the places.
        names = [p['name'] for p in get('/api/search/all?q=zagreb')['places']]
        self.assertIn('GRAD ZAGREB', names)
        self.assertFalse([n for n in names if 'JEDINICA' in n or 'SAŽETAK' in n.upper()])
        self.assertEqual(get('/api/search/all?q=a'), {'people': [], 'places': [], 'parties': []})


class PersonReview(unittest.TestCase):
    """The review page's decisions file, read by both person commands."""

    def setUp(self):
        import tempfile
        from elections import person_review
        self.mod = person_review
        self.old = person_review.PATH
        person_review.PATH = Path(tempfile.mkdtemp()) / 'person_review.json'
        self.addCleanup(lambda: setattr(person_review, 'PATH', self.old))

    def test_decisions_become_aliases_and_splits(self):
        import django
        import os
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.management.commands.merge_person_aliases import reviewed_aliases
        from elections.management.commands.split_persons import reviewed_distinct
        self.assertEqual((reviewed_aliases(), reviewed_distinct()), ([], []))
        self.mod.save({
            'merges': {'ANA KOVAČ|ANA KOVAČ HORVAT': {'decision': 'same', 'note': 'ista općina', 'date': '2026-12-01'},
                       'IVO BAN|IVO BAN BANIĆ': {'decision': 'different', 'note': '', 'date': '2026-12-01'}},
            'splits': {'MARKO MARIĆ|': {'decision': 'split', 'note': '', 'date': '2026-12-01',
                                        'groups': [{'label': 'Klis, 2017.', 'selectors': [['local_mayor', 2017, 439, 'MARKO MARIĆ']]}]}},
        })
        self.assertEqual(reviewed_aliases(), [('ANA KOVAČ HORVAT', 'ANA KOVAČ', 'review page 2026-12-01: ista općina')])
        self.assertEqual(reviewed_distinct(), [('MARKO MARIĆ', 'Klis, 2017.', [('local_mayor', 2017, 439, 'MARKO MARIĆ')],
                                                'review page 2026-12-01: split')])


class PrivateAddresses(unittest.TestCase):
    """DIP prints home addresses beside two namesakes born in one year."""

    def test_no_name_holds_a_birth_year_or_address(self):
        import django
        import os
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.importers.name_utils import strip_birth_address
        from elections.models import ListCandidate, ListHolder, Person
        self.assertEqual(strip_birth_address('ANA ANIĆ, rođ. 1974., MJESTO, ULICA 1'), ('ANA ANIĆ', True))
        self.assertEqual(strip_birth_address('ANA ANIĆ, rođ. 1974.'), ('ANA ANIĆ, rođ. 1974.', False))
        self.assertFalse(Person.objects.filter(last_name__iregex=r'ro[đd]\.?\s*[0-9]{4}').exists())
        for model in (ListCandidate, ListHolder):
            printed = model.objects.filter(printed_name__iregex=r'ro[đd]\.?\s*[0-9]{4}').values_list('printed_name', flat=True)
            self.assertFalse([n for n in printed if strip_birth_address(n)[1]])


class SplitSuggestions(unittest.TestCase):
    """split_persons reads council lists beside candidacies."""

    def test_council_lists_count_and_can_be_split(self):
        import django
        import os
        from types import SimpleNamespace
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.management.commands.review_persons import _list_row
        from elections.management.commands.split_persons import Command, list_rows
        rows = list_rows(person__normalized_name='IVAN HREN')
        self.assertEqual(sorted(r.electoral_list.election_round.election.year for r in rows), [2005, 2009, 2021, 2025])
        # The page's selector for a row picks that row and no other.
        for row in rows:
            r = _list_row(row)
            selector = (r['slug'], r['year'], r['district'], r['prefix'])
            self.assertEqual([x for x in rows if Command._matches(x, selector)], [row])
        # A council and an assembly list in one year are no clash; two councils are.
        keys = {Command._polling_key(r) for r in rows}
        self.assertEqual(keys, {('council', 2005), ('council', 2009), ('assembly', 2021), ('council', 2025)})
        at = lambda y: SimpleNamespace(electoral_list=SimpleNamespace(
            election_round=SimpleNamespace(election=SimpleNamespace(year=y))))
        self.assertTrue(Command._has_gap([at(1990), at(2005)]))
        self.assertFalse(Command._has_gap([at(1990), at(2001), at(2005)]))

    def test_geography_and_known_councillors(self):
        import django
        import os
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.models import Candidacy, Person
        from elections.management.commands.split_persons import Command, list_rows
        # Ivan Vrkić: Obrovac (Zadarska) and Osijek, on the unlabelled row and his
        # labelled namesake together; a 1993 ward counts by its town.
        rows = [*Candidacy.objects.filter(person__normalized_name='IVAN VRKIC'),
                *list_rows(person__normalized_name='IVAN VRKIC')]
        geo = Command.geography(rows)
        self.assertTrue({'ZADARSKA ŽUPANIJA', 'OSJEČKO-BARANJSKA ŽUPANIJA'} <= set(geo['counties']))
        self.assertIn('OBROVAC', geo['towns'])
        # Katarina Peović's 2025 Zagreb list row is on her one row (KNOWN_COUNCILLORS).
        self.assertEqual(list(Person.objects.filter(normalized_name='KATARINA PEOVIC')
                              .values_list('disambiguation', flat=True)), [''])

    def test_gemini_hints_are_well_formed(self):
        from elections.person_review import gemini_hints
        hints = gemini_hints()
        self.assertGreaterEqual(len(hints), 246)
        for key, h in hints.items():
            self.assertIn('|', key)
            self.assertIn(h['verdict'], {'ISTA', 'RAZLIČITE', 'DJELOMIČNO', 'NEPOZNATO'})
            for s in h['sources']:
                self.assertRegex(s['url'], r'^https?://')
                self.assertIn(s['check'], {'ok', 'pdf', 'noname', 'closed'})

    def test_merge_pairs_read_council_lists(self):
        import django
        import os
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.management.commands.merge_person_aliases import Command
        from elections.management.commands.split_persons import list_rows
        # Any council-list person will do: a merge may remove a named one.
        row = next(r for r in list_rows(electoral_list__election_round__election__year=2025)
                   if r.municipality_id)
        self.assertIn(('council', 2025), Command._elections(row.person))
        self.assertIn(('m', row.municipality_id), Command._list_places(row.person))

    def test_woman_keeps_her_latest_surname(self):
        import django
        import os
        from unittest import mock
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projekt_izbori.settings')
        django.setup()
        from elections.management.commands import merge_person_aliases as m
        with mock.patch.object(m.Command, '_elections', side_effect=lambda p: p), \
                mock.patch.object(m, 'one_woman', return_value=True) as woman:
            old, new = {('council', 2021)}, {('council', 2025)}
            self.assertTrue(m.keeps_short(new, old))
            self.assertFalse(m.keeps_short(old, new))
            self.assertFalse(m.keeps_short(new, new))
            woman.return_value = False                  # a man, another town or another party
            self.assertFalse(m.keeps_short(new, old))


class Coverage(unittest.TestCase):
    """Pokrivenost podataka: what is stored per election, read off the data."""

    def test_cells(self):
        d = get('/api/analytics/coverage')
        at = {(c['group'], c['year']): c for c in d['cells']}
        self.assertEqual(at[('sabor', 2024)]['level'], 'station')
        self.assertEqual(at[('sabor', 1995)]['level'], 'national')
        self.assertEqual(at[('sabor', 1990)]['level'], 'unit')
        self.assertEqual(at[('zd', 1997)]['level'], 'county')
        self.assertEqual(at[('councils', 2009)]['level'], 'municipality')
        self.assertEqual(at[('sabor', 2011)]['elected'], {'source': 'roster', 'n': 151})
        self.assertEqual(at[('sabor', 2003)]['candidates_known'], 'some')     # only district XII
        self.assertEqual(at[('sabor', 2020)]['candidates_known'], 'all')
        self.assertEqual(at[('councils', 2005)]['candidates_known'], 'holders')
        self.assertEqual(at[('exec', 2025)]['nominators'], 1.0)
        self.assertIsNone(at[('councils', 2025)]['elected'])
        # A kind's offices: every načelnik and župan race shares the stations,
        # city and municipal councils split them.
        self.assertLess(at[('exec', 2025)]['stations'], 7000)
        self.assertGreater(at[('councils', 2025)]['stations'], 6000)
        self.assertEqual(len({(c['group'], c['year']) for c in d['cells']}), len(d['cells']))


class PageMeta(unittest.TestCase):
    """Each page carries its own title, description and link preview
    (webapp/meta.py), since a crawler reading a shared link runs no script."""

    def head(self, path):
        html = client.get(path).get_data(as_text=True)
        tag = lambda pat: (re.search(pat, html) or [None, None])[1]
        return {'title': tag(r'<title>(.*?)</title>'), 'description': tag(r'name="description" content="(.*?)"'),
                'og_title': tag(r'property="og:title" content="(.*?)"'), 'og_image': tag(r'property="og:image" content="(.*?)"')}

    def test_every_route_has_its_own_title(self):
        from app import SPA_ROUTES
        from webapp.meta import PAGE_META
        seen = {}
        for slug in SPA_ROUTES:
            with self.subTest(slug=slug):
                self.assertIn(slug, PAGE_META)                      # a new page needs its title
                h = self.head(f'/{slug}')
                self.assertTrue(h['title'].endswith('· Projekt Izbori'))
                self.assertGreater(len(h['description']), 40)
                self.assertEqual(h['og_title'], h['title'])
                self.assertNotIn(h['title'], seen, seen.get(h['title']))
                seen[h['title']] = slug
        self.assertEqual(self.head('/')['title'], 'Projekt Izbori')

    def test_deep_links_name_what_they_show(self):
        self.assertEqual(self.head('/politicar/1952-jakov-vetma')['title'], 'Jakov Vetma · Projekt Izbori')
        self.assertEqual(self.head('/politicar/1952-x/5-y')['title'], 'Jakov Vetma i Zoran Milanović · Projekt Izbori')
        klis = self.head('/mjesto/439-klis')
        self.assertEqual(klis['title'], 'Klis · Projekt Izbori')
        self.assertIn('Općina Klis, Splitsko-dalmatinska županija', klis['description'])
        self.assertEqual(self.head('/stranke/8-hdz')['title'], 'Hrvatska demokratska zajednica (HDZ) · Projekt Izbori')
        # An id that does not exist still opens the page, with the section's title.
        self.assertEqual(self.head('/mjesto/999999-nema')['title'], 'Općine i gradovi · Projekt Izbori')
        self.assertEqual(self.head('/politicar/nista')['title'], 'Političari · Projekt Izbori')

    def test_icons_and_preview_are_served(self):
        img = self.head('/')['og_image']
        self.assertTrue(img.startswith('http') and 'og-image.png' in img)
        for path, mime in (('/favicon.ico', 'image/png'), ('/static/favicon.svg', 'image/svg+xml'),
                           ('/static/favicon-32.png', 'image/png'), ('/static/apple-touch-icon.png', 'image/png'),
                           ('/static/og-image.png', 'image/png')):
            with self.subTest(path=path):
                r = client.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.mimetype, mime)
                r.close()
        png = (ROOT / 'static' / 'og-image.png').read_bytes()
        self.assertEqual((int.from_bytes(png[16:20], 'big'), int.from_bytes(png[20:24], 'big')), (1200, 630))


class FrontendFiles(unittest.TestCase):
    """The site script is split into static/js/*.js files that share one
    global scope and load in the order templates/index.html lists them."""

    @classmethod
    def setUpClass(cls):
        html = (ROOT / 'templates' / 'index.html').read_text(encoding='utf-8')
        cls.order = re.findall(r"asset\('js/([\w-]+\.js)'\)", html)
        cls.html = html

    def test_every_listed_asset_exists(self):
        self.assertIn("asset('css/app.css')", self.html)
        self.assertTrue((ROOT / 'static' / 'css' / 'app.css').exists())
        self.assertEqual(self.order[-1], 'boot.js')        # starts the app: must be last
        for f in self.order:
            with self.subTest(file=f):
                self.assertTrue((ROOT / 'static' / 'js' / f).exists())
        listed = set(self.order)
        on_disk = {p.name for p in (ROOT / 'static' / 'js').glob('*.js')}
        self.assertEqual(on_disk - listed, set(), 'a script on disk that the page never loads')

    def test_party_logos_have_an_author_and_a_licence(self):
        logos = json.loads((ROOT / 'static' / 'party_logos.json').read_text(encoding='utf-8'))
        folder = ROOT / 'static' / 'img' / 'logos'
        self.assertEqual({p.name for p in folder.iterdir() if not p.name.startswith('.')}, {v['file'] for v in logos.values()})
        for number, logo in logos.items():
            with self.subTest(party=number):
                self.assertTrue(logo['author'] and logo['license'] and logo['title'])
                self.assertTrue(logo['page'].startswith('https://commons.wikimedia.org/wiki/File:'))
                # Every licence but the public domain is linked.
                self.assertTrue(logo['license'] == 'javno dobro' or logo['license_url'].startswith('http'))

    def test_no_name_declared_twice(self):
        """The files share one global scope: a `const`/`let`/`class` declared at
        the top of two files is a SyntaxError that stops the second file
        loading (sabor-prediction.js once reused `_pred`, Predsjednički's
        state)."""
        seen, clashes = {}, []
        for f in self.order:
            text = (ROOT / 'static' / 'js' / f).read_text(encoding='utf-8')
            for m in re.finditer(r'^(?:const|let|class)\s+([A-Za-z_$][\w$]*)', text, re.M):
                name = m.group(1)
                if name in seen and seen[name] != f:
                    clashes.append(f'{name}: {seen[name]} and {f}')
                seen.setdefault(name, f)
        self.assertEqual(clashes, [])

    def test_no_load_time_reference_to_a_later_file(self):
        """Code that runs while a file loads (top-level statements) may not
        pass or call a function declared in a file loaded after it: in one
        script that worked by hoisting, across files it is a ReferenceError
        (location.js once passed loadLocationResults, from results.js)."""
        declared = {}
        for i, f in enumerate(self.order):
            text = (ROOT / 'static' / 'js' / f).read_text(encoding='utf-8')
            for m in re.finditer(r'^(?:async )?function\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)',
                                 text, re.M):
                declared.setdefault(m.group(1) or m.group(2), i)
        problems = []
        for i, f in enumerate(self.order):
            lines = (ROOT / 'static' / 'js' / f).read_text(encoding='utf-8').split('\n')
            for n, line in enumerate(lines, 1):
                if line.startswith((' ', '\t', '//', '}')):
                    continue
                names = re.findall(r'[(,]\s*([A-Za-z_$][\w$]*)\s*[),]', line) + re.findall(r'^([A-Za-z_$][\w$]*)\(', line)
                for name in names:
                    j = declared.get(name)
                    if j is not None and j > i:
                        problems.append(f'{f}:{n} uses {name} from {self.order[j]}')
        self.assertEqual(problems, [])

if __name__ == '__main__':
    unittest.main()
