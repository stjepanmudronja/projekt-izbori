"""Izbori bez protukandidata (Analitika): races with a single candidate.

Načelnici, gradonačelnici and župani 2009-2025: a race whose round 1 had one
candidate (that candidate is elected). Per election and kind (općina / grad
/ županija): how many, who, nominated by whom, whether they were the
incumbent, and turnout against contested races of the same kind. Plus
1993's and 1997's single-member council and county-assembly wards with one
candidate. 1997 is complete; most 1993 reports name only each ward's winner
(`winner_only`, see /api/lokalni/wards), so 1993 is a lower bound.

A race is one ElectoralDistrict (numbered by its municipality's or county's
pk, as in incumbency.exec_races); its turnout is the TurnoutData of the
stations that reported for it in round 1.
"""
import re
from collections import Counter, defaultdict

from flask import jsonify

from webapp.core import app, db, static_cache
from webapp.incumbency import EXEC_SLUGS, exec_races
from webapp.models import RegisteredParty
from webapp.parties import _party_matcher
from webapp.switchers import _INDEPENDENT_RE, _OWN_LIST_RE

KINDS = {'local_mayor': 'opcina', 'local_city_mayor': 'grad', 'local_county_prefect': 'zupanija'}
KIND_LABELS = {'opcina': 'Općine (načelnici)', 'grad': 'Gradovi (gradonačelnici)', 'zupanija': 'Županije (župani)'}
WARD_KINDS = {'local_council_ward': 'vijece', 'local_county_assembly_ward': 'skupstina'}
INDEPENDENT = ('NEZ', 'Nezavisni kandidati')


def _rows(sql, **kw):
    return db.session.execute(db.text(sql), kw).fetchall()


def _party_of(nominators, year, match, reg):
    """(key, label) of the leading nominator: a register party, a printed
    party the register lacks, or independents."""
    if not nominators:
        return INDEPENDENT
    first = nominators[0]
    if _OWN_LIST_RE.search(first) or _INDEPENDENT_RE.match(first):
        return INDEPENDENT
    pid = match(first, year)
    if pid and pid in reg:
        p = reg[pid]
        return (f'r{pid}', p.short_name or p.name)
    abbr = first.rsplit(' - ', 1)[-1].strip() if ' - ' in first else first
    return (f'w:{abbr.upper()}', abbr)


def _turnout(reg, cast):
    return round(cast / reg * 100, 2) if reg else None


def _ward_party(list_name):
    m = re.search(r'\(([^()]*)\)\s*$', list_name or '')
    return m.group(1).strip() if m else ''


@app.route('/api/analytics/bez-protukandidata')
@static_cache
def unopposed():
    cands = _rows("""
        select e.year, et.slug, ed.id, ed.number, c.person_id, p.first_name || ' ' || p.last_name, el.id,
               coalesce((select sum(lr.votes) from elections_listresult lr where lr.electoral_list_id = el.id), 0)
        from elections_electorallist el
        join elections_electoraldistrict ed on ed.id = el.district_id
        join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
        join elections_election e on e.id = er.election_id
        join elections_electiontype et on et.id = e.election_type_id
        join elections_candidacy c on c.electoral_list_id = el.id
        join elections_person p on p.id = c.person_id
        where et.slug in :slugs""", slugs=EXEC_SLUGS)
    turnout = {d: (int(r or 0), int(c or 0)) for d, r, c in _rows("""
        with st as (
            select distinct el.district_id d, el.election_round_id r, lr.polling_station_id s
            from elections_listresult lr
            join elections_electorallist el on el.id = lr.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug in :slugs)
        select st.d, sum(td.registered_voters), sum(td.ballots_cast) from st
        join elections_turnoutdata td on td.election_round_id = st.r and td.polling_station_id = st.s
        group by 1""", slugs=EXEC_SLUGS)}
    nominators = defaultdict(list)
    for lid, name in _rows("""
            select lp.electorallist_id, pa.name from elections_electorallist_parties lp
            join elections_party pa on pa.id = lp.party_id
            join elections_electorallist el on el.id = lp.electorallist_id
            join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug in :slugs order by lp.id""", slugs=EXEC_SLUGS):
        nominators[lid].append(name)
    munis = {i: (n, cc, cn) for i, n, cc, cn in _rows("""
        select m.id, m.name, c.code, c.name from elections_municipality m join elections_county c on c.id = m.county_id""")}
    counties = {i: (n, code) for i, n, code in _rows('select id, name, code from elections_county')}
    match = _party_matcher()
    reg = {p.id: p for p in RegisteredParty.query}
    previous = {key: r['cands'][0][1] for key, r in exec_races().items()}

    races = defaultdict(list)
    for year, slug, did, num, pid, name, lid, votes in cands:
        races[(year, slug, did, num)].append({'person_id': pid, 'name': name, 'list_id': lid, 'votes': int(votes)})
    years = sorted({k[0] for k in races})
    prev_year = {y: years[i - 1] for i, y in enumerate(years) if i}

    summary = defaultdict(lambda: {'races': 0, 'unopposed': 0})
    tsum = defaultdict(lambda: {'u_reg': 0, 'u_cast': 0, 'c_reg': 0, 'c_cast': 0})
    rows, people, party_count, muni_years = [], {}, {}, defaultdict(list)
    for (year, slug, did, num), cs in races.items():
        if not any(c['votes'] for c in cs):
            continue
        kind = KINDS[slug]
        alone = len(cs) == 1
        summary[(year, kind)]['races'] += 1
        reg_v, cast = turnout.get(did, (0, 0))
        t = tsum[(year, kind)]
        t['u_reg' if alone else 'c_reg'] += reg_v
        t['u_cast' if alone else 'c_cast'] += cast
        if not alone:
            continue
        summary[(year, kind)]['unopposed'] += 1
        c = cs[0]
        place_key = ('c' if kind == 'zupanija' else 'm', num)
        if kind == 'zupanija':
            place, ccode = counties.get(num, ('', ''))
            county = place
        else:
            place, ccode, county = munis.get(num, ('', '', ''))
            muni_years[num].append(year)
        noms = nominators.get(c['list_id'], [])
        pkey, plabel = _party_of(noms, year, match, reg)
        py = prev_year.get(year)
        # 2009 was the first direct election: nobody was an elected incumbent.
        incumbent = (previous.get((place_key, py)) == c['person_id']) if py else None
        rows.append({'year': year, 'kind': kind, 'place': place, 'place_id': num if kind != 'zupanija' else None,
                     'county': county, 'county_code': ccode, 'name': c['name'], 'person_id': c['person_id'],
                     'votes': c['votes'], 'registered': reg_v, 'cast': cast, 'turnout': _turnout(reg_v, cast),
                     'nominators': noms, 'party': pkey, 'incumbent': incumbent})
        p = people.setdefault(c['person_id'], {'person_id': c['person_id'], 'name': c['name'], 'years': [], 'places': []})
        p['years'].append(year)
        if place not in p['places']:
            p['places'].append(place)
        pc = party_count.setdefault(pkey, {'key': pkey, 'label': plabel, 'total': 0, 'by_year': Counter()})
        pc['total'] += 1
        pc['by_year'][year] += 1

    rows.sort(key=lambda r: (-r['year'], r['kind'] != 'zupanija', r['kind'] != 'grad', r['place']))
    repeat = sorted((p for p in people.values() if len(p['years']) > 1),
                    key=lambda p: (-len(p['years']), p['name']))
    for p in repeat:
        p['years'].sort()

    # Wards, 1993 and 1997.
    ward_rows, ward_sum = [], defaultdict(lambda: {'wards': 0, 'unopposed': 0, 'winner_only': 0})
    for year, slug, did, num, ncand, nres, name, pid, list_name, votes in _rows("""
            select e.year, et.slug, ed.id, ed.number, count(distinct c.id), count(cr.id),
                   min(p.first_name || ' ' || p.last_name), min(c.person_id), min(el.name), sum(cr.votes)
            from elections_electoraldistrict ed
            join elections_election e on e.id = ed.election_id
            join elections_electiontype et on et.id = e.election_type_id
            join elections_electorallist el on el.district_id = ed.id
            join elections_candidacy c on c.electoral_list_id = el.id
            join elections_person p on p.id = c.person_id
            left join elections_candidateresult cr on cr.candidacy_id = c.id
            where et.slug in :slugs group by 1, 2, 3, 4""", slugs=tuple(WARD_KINDS)):
        kind = WARD_KINDS[slug]
        s = ward_sum[(year, kind)]
        s['wards'] += 1
        if ncand != 1:
            continue
        if not nres:
            s['winner_only'] += 1
            continue
        s['unopposed'] += 1
        base, ward = divmod(num, 100)
        if kind == 'skupstina':
            place, ccode = counties.get(base, ('', ''))
            pid_place = None
        else:
            place, ccode, _c = munis.get(base, ('', '', ''))
            pid_place = base
        ward_rows.append({'year': year, 'kind': kind, 'place': place, 'place_id': pid_place, 'ward': ward,
                          'name': name, 'person_id': pid, 'party': _ward_party(list_name), 'votes': int(votes or 0)})
    ward_rows.sort(key=lambda r: (r['year'], r['kind'], r['place'], r['ward']))

    return jsonify({
        'years': years,
        'kinds': [{'key': k, 'label': v} for k, v in KIND_LABELS.items()],
        'summary': [{'year': y, 'kind': k, **v} for (y, k), v in sorted(summary.items())],
        'turnout': [{'year': y, 'kind': k,
                     'unopposed': _turnout(v['u_reg'], v['u_cast']), 'contested': _turnout(v['c_reg'], v['c_cast'])}
                    for (y, k), v in sorted(tsum.items())],
        'races': rows,
        'repeat': repeat,
        'parties': sorted(({**p, 'by_year': dict(p['by_year'])} for p in party_count.values()),
                          key=lambda p: -p['total']),
        'party_labels': {p['key']: p['label'] for p in party_count.values()},
        'map': {str(k): sorted(v) for k, v in muni_years.items()},
        'wards': [{'year': y, 'kind': k, **v} for (y, k), v in sorted(ward_sum.items())],
        'ward_rows': ward_rows,
    })
