"""Pokrivenost podataka (Analitika): what the database holds for every
election and what is missing, read off the data itself.

Per election kind and year:
- `level`: the level results are stored at, from the polling stations
  the results hang off: `station` (real biračka mjesta), `municipality` (one
  `sažetak` station per town), `county` (one per county, in its
  "<ŽUPANIJA> (SAŽETAK)" pseudo-town), `national` (county 99, the country's
  summary), or `unit` for the 1990 chambers, whose one station per unit sits
  under county 99 but is a unit's figure, not the country's;
- `stations`: how many real stations;
- `lists`, `candidates` (people with a candidacy), `lists_named` (share of
  lists whose candidates are known), `holders` (council list leaders,
  2001-2009, `ListHolder`);
- `elected`: where who won comes from (`roster`, `mandates`, `results`) and
  how many, or None where the seats are not stored (councils);
- `nominators`: for executive races, the share of candidates whose
  nominating parties are known (set_local_nominators);
- `turnout`: whether turnout is stored;
- `note`: what is missing (NOTES, else DEFAULT_NOTES); the level column
  already says what INCOMPLETE_COVERAGE does.
"""
from collections import defaultdict

from flask import jsonify

from webapp.common import SABOR_1990_SLUGS
from webapp.core import app, db, static_cache

EXEC = ('local_mayor', 'local_city_mayor', 'local_county_prefect')
DEPUTY = ('local_deputy_mayor', 'local_deputy_city_mayor', 'local_deputy_county_prefect')
# (key, label, election types, results module on the site)
GROUPS = [
    ('presidential', 'Predsjednički izbori', ('presidential',), 'results-predsjednicki'),
    ('sabor', 'Sabor', ('sabor',) + tuple(sorted(SABOR_1990_SLUGS)), 'sabor-analysis'),
    ('zd', 'Županijski dom', ('sabor_zupanijski',), 'sabor-analysis'),
    ('eu', 'Europski parlament', ('eu_parliament',), 'results-eu'),
    ('exec', 'Načelnici, gradonačelnici i župani', EXEC, 'results-lokalni'),
    ('deputy', 'Zamjenici načelnika, gradonačelnika i župana', DEPUTY, 'results-lokalni'),
    ('councils', 'Gradska i općinska vijeća', ('local_city_council', 'local_municipal_council', 'local_kotar_assembly'), 'results-lokalni'),
    ('assemblies', 'Županijske skupštine', ('local_county_assembly',), 'results-lokalni'),
    ('wards', 'Izborne jedinice vijeća i skupština', ('local_council_ward', 'local_county_assembly_ward'), 'results-lokalni'),
]
GROUP_OF = {slug: key for key, _l, slugs, _m in GROUPS for slug in slugs}
LEVELS = ('station', 'municipality', 'county', 'unit', 'national')

# What the numbers do not say. Keyed (group, year).
NOTES = {
    ('sabor', 1990): 'Tri vijeća (Društveno-političko, općina, udruženog rada); Vijeće udruženog rada bez 4 od 160 jedinica, kojih nema u izvješću, a jedinica Karlovac II bez glasova (skenirano izvješće odrezano).',
    ('sabor', 1992): 'Državna lista po izbornim jedinicama, 60 jedinica pojedinačno i manjinske jedinice; bez biračkih mjesta.',
    ('sabor', 2000): 'Bez XI. (dijaspora) i XII. (manjine) izborne jedinice: datoteke nisu objavljene. Kandidati na listama nisu objavljeni, zastupnici ni popisom.',
    ('sabor', 2003): 'Kandidati na listama nisu objavljeni (samo XII. jedinica); zastupnici iz popisa.',
    ('sabor', 2007): 'Kandidati na listama nisu objavljeni (samo XII. jedinica); zastupnici iz popisa; biračka mjesta samo brojem.',
    ('sabor', 2011): 'Kandidati na listama nisu objavljeni (samo XII. jedinica); zastupnici iz popisa.',
    ('sabor', 1995): 'Državna lista, dijaspora, 28 jedinica pojedinačno i manjinske jedinice; samo zbroj, bez biračkih mjesta.',
    ('presidential', 1992): 'Samo državni zbroj.',
    ('presidential', 1997): 'Samo državni zbroj.',
    ('zd', 1993): 'Po županiji; predsjednikova imenovanja (do 5) nisu u izvješću.',
    ('zd', 1997): 'Po županiji; predsjednikova imenovanja (do 5) nisu u izvješću.',
    ('councils', 1993): 'Liste i izborne jedinice; kandidati na listama nisu objavljeni.',
    ('councils', 1997): 'Liste i izborne jedinice; kandidati na listama nisu objavljeni. Izvješće Vukovarsko-srijemske bez dvije stranice (Vinkovci: liste i jedinice I.–II.).',
    ('councils', 2001): 'Samo nositelji lista, kandidati nisu objavljeni.',
    ('councils', 2005): 'Samo nositelji lista, kandidati nisu objavljeni.',
    ('councils', 2009): 'Samo nositelji lista, kandidati nisu objavljeni.',
    ('exec', 2009): 'Prvi neposredni izbori; predlagatelji iz izvješća o rezultatima.',
    ('wards', 1993): 'Mnoge općine objavile samo izabrane, bez glasova ostalih kandidata.',
}

DEFAULT_NOTES = {
    'councils': 'Samo liste: kandidati na listama nisu u bazi.',
    'assemblies': 'Samo liste: kandidati na listama nisu u bazi.',
}


def _rows(q, **kw):
    return db.session.execute(db.text(q), kw).fetchall()


def _coverage():
    elections = _rows("""
        select e.id, e.year, et.slug from elections_election e
        join elections_electiontype et on et.id = e.election_type_id""")
    group_of = {eid: GROUP_OF.get(slug) for eid, _y, slug in elections}
    slug_of = {eid: slug for eid, _y, slug in elections}
    year_of = {eid: y for eid, y, _s in elections}

    # Where results hang: per kind and year, distinct stations by level (a
    # kind's offices share stations — every načelnik and župan race — or
    # split them — city and municipal councils —, so neither a sum nor a max
    # over its election types is right).
    levels = defaultdict(lambda: defaultdict(int))
    slugs = list(GROUP_OF)
    for g, y, kind, n in _rows("""
            -- Turnout rows name every station of a round; a round without
            -- them (the 1993/1997 wards) is read off its results. Reading
            -- every result row instead takes 25 s.
            with bare as (select er.id from elections_electionround er
                          where not exists (select 1 from elections_turnoutdata t where t.election_round_id = er.id)),
            st as (
                select distinct grp.g, e.year y, (et.slug = any(:units)) unit, x.ps from (
                    select election_round_id r, polling_station_id ps from elections_turnoutdata
                    union select el.election_round_id, lr.polling_station_id from elections_listresult lr
                    join elections_electorallist el on el.id = lr.electoral_list_id
                    where el.election_round_id in (select id from bare)
                    union select el.election_round_id, cr.polling_station_id from elections_candidateresult cr
                    join elections_candidacy c on c.id = cr.candidacy_id
                    join elections_electorallist el on el.id = c.electoral_list_id
                    where el.election_round_id in (select id from bare)
                ) x join elections_electionround er on er.id = x.r
                join elections_election e on e.id = er.election_id
                join elections_electiontype et on et.id = e.election_type_id
                join unnest(cast(:slugs as text[]), cast(:groups as text[])) as grp(slug, g) on grp.slug = et.slug)
            select st.g, st.y, case when st.unit then 'unit'
                              when c.code = '99' then 'national'
                              when m.name like '%(SAŽETAK)' then 'county'
                              when ps.location ilike 'sažetak%' then 'municipality'
                              else 'station' end, count(*)
            from st join elections_pollingstation ps on ps.id = st.ps
            join elections_municipality m on m.id = ps.municipality_id
            join elections_county c on c.id = m.county_id
            group by 1, 2, 3""", slugs=slugs, groups=[GROUP_OF[x] for x in slugs], units=sorted(SABOR_1990_SLUGS)):
        levels[(g, y)][kind] += n

    lists = defaultdict(lambda: [0, 0, 0])          # election -> [lists, lists with candidates, with nominators]
    for eid, n, named, nominated in _rows("""
            select er.election_id, count(*),
                   count(*) filter (where exists (select 1 from elections_candidacy c where c.electoral_list_id = el.id)),
                   count(*) filter (where exists (select 1 from elections_electorallist_parties lp where lp.electorallist_id = el.id))
            from elections_electorallist el join elections_electionround er on er.id = el.election_round_id
            where er.round_number = 1 group by 1"""):
        lists[eid] = [n, named, nominated]
    people = dict(_rows("""
        select er.election_id, count(distinct c.person_id) from elections_candidacy c
        join elections_electorallist el on el.id = c.electoral_list_id
        join elections_electionround er on er.id = el.election_round_id group by 1"""))
    holders = dict(_rows("""
        select er.election_id, count(*) from elections_listholder h
        join elections_electorallist el on el.id = h.electoral_list_id
        join elections_electionround er on er.id = el.election_round_id group by 1"""))
    roster = dict(_rows('select election_id, count(*) from elections_parliamentmember group by 1'))
    mandates = dict(_rows("""
        select er.election_id, count(*) from elections_electedmandate m
        join elections_candidacy c on c.id = m.candidacy_id
        join elections_electorallist el on el.id = c.electoral_list_id
        join elections_electionround er on er.id = el.election_round_id group by 1"""))
    turnout = {eid for (eid,) in _rows("""
        select distinct er.election_id from elections_turnoutdata t
        join elections_electionround er on er.id = t.election_round_id""")}

    cells = {}
    for eid in group_of:
        g, y = group_of[eid], year_of[eid]
        if not g:
            continue
        c = cells.setdefault((g, y), {'group': g, 'year': y, 'levels': levels[(g, y)], 'lists': 0, 'lists_named': 0,
                                      'nominated': 0, 'candidates': 0, 'holders': 0, 'roster': 0, 'mandates': 0,
                                      'turnout': False, 'types': []})
        c['types'].append(slug_of[eid])
        n, named, nominated = lists[eid]
        c['lists'] += n
        c['lists_named'] += named
        c['nominated'] += nominated
        c['candidates'] += people.get(eid, 0)
        c['holders'] += holders.get(eid, 0)
        c['roster'] += roster.get(eid, 0)
        c['mandates'] += mandates.get(eid, 0)
        c['turnout'] = c['turnout'] or eid in turnout

    out = []
    for (g, y), c in sorted(cells.items(), key=lambda kv: kv[0][1]):
        # Real stations if any; else where most results sit (the Županijski
        # dom's 20 county summaries outnumber Grad Zagreb's town summary).
        lv = c['levels']
        level = 'station' if lv.get('station') else max(lv, key=lambda k: (lv[k], -LEVELS.index(k))) if lv else None
        if c['roster']:
            elected = {'source': 'roster', 'n': c['roster']}
        elif c['mandates']:
            elected = {'source': 'mandates', 'n': c['mandates']}
        elif g in ('presidential', 'exec', 'deputy', 'wards') or (g == 'sabor' and y >= 2015):
            elected = {'source': 'results', 'n': None}
        else:
            elected = None
        # Candidates are "known" when every list names them; a few lists
        # without a candidacy (a list with no votes) do not change that.
        share = c['lists_named'] / c['lists'] if c['lists'] else 0
        candidates = 'all' if share >= 0.98 else 'some' if c['candidates'] else 'holders' if c['holders'] else 'none'
        out.append({
            'group': g, 'year': y, 'level': level,
            'stations': c['levels'].get('station', 0),
            'lists': c['lists'], 'candidates_known': candidates, 'candidates': c['candidates'],
            'lists_named': round(share, 3), 'holders': c['holders'],
            'elected': elected,
            'nominators': round(c['nominated'] / c['lists'], 3) if g == 'exec' and c['lists'] else None,
            'turnout': c['turnout'],
            'note': NOTES.get((g, y)) or DEFAULT_NOTES.get(g),
        })
    return out


@app.route('/api/analytics/coverage')
@static_cache
def coverage():
    return jsonify({
        'groups': [{'key': k, 'label': label, 'module': mod} for k, label, _s, mod in GROUPS],
        'cells': _coverage(),
    })
