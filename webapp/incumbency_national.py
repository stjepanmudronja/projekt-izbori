"""Ponovni izbor, Sabor and Europski parlament: who is elected again.

The local page (incumbency.py) follows one office in one place. Here an
election's elected members are compared with the previous election's:
re-elected, stood and lost (only where every list's candidates are
published: Sabor from 2015, every EP election), or did not stand.

Elected, as on Žene u politici: Sabor rosters (ParliamentMember) for
1990 (the three chambers together), 1992, 1995, 2003, 2007 and 2011, the seat
winners off the votes from 2015 (sabor_seat_winner_candidacy_ids, as
elected, before any substitutions), and the stored MEPs (ElectedMandate).
2000 has no names, so 1995 -> 2000 and 2000 -> 2003 are not compared.
People are linked by Person, so a namesake counts as the same person.
"""
from collections import defaultdict

from flask import jsonify

from webapp.common import sabor_seat_winner_candidacy_ids
from webapp.core import app, db, static_cache
from webapp.municipality_map import _map_party

SABOR_ROSTER_SLUGS = ('sabor', 'sabor_dpv', 'sabor_vo', 'sabor_vur')
SABOR_NO_NAMES = {2000}
ROMAN = ['', 'I.', 'II.', 'III.', 'IV.', 'V.', 'VI.', 'VII.', 'VIII.', 'IX.', 'X.', 'XI.']


def _rows(sql, **kw):
    return db.session.execute(db.text(sql), kw).fetchall()


def _district(year, number):
    """Sabor 2003+ district label, None for 1990-1995 (other systems)."""
    if year < 2003 or not number:
        return None
    if number >= 121:
        return 'XII. (manjine)'
    return f'{ROMAN[number]} izborna jedinica' if number < len(ROMAN) else None


def _collect():
    """{'sabor'|'eu': {year: {pid: {name, party, label, district}}}}, and the
    candidates of each full election {kind: {year: set(pid)}}."""
    elected = {'sabor': defaultdict(dict), 'eu': defaultdict(dict)}
    stood = {'sabor': defaultdict(set), 'eu': defaultdict(set)}
    names = {}
    for year, pid, first, last, party, dnum in _rows("""
            select e.year, pm.person_id, p.first_name, p.last_name, pm.party, ed.number
            from elections_parliamentmember pm
            join elections_person p on p.id = pm.person_id
            join elections_election e on e.id = pm.election_id
            join elections_electiontype et on et.id = e.election_type_id
            left join elections_electoraldistrict ed on ed.id = pm.district_id
            where et.slug in :slugs""", slugs=SABOR_ROSTER_SLUGS):
        names[pid] = f'{first} {last}'
        elected['sabor'][year].setdefault(pid, {'party_name': party or '', 'district': _district(year, dnum)})
    roster_years = set(elected['sabor'])

    cands = {}
    rounds = defaultdict(set)
    for slug, year, er_id, cid, pid, first, last, list_name, dnum in _rows("""
            select et.slug, e.year, er.id, c.id, c.person_id, p.first_name, p.last_name, el.name, ed.number
            from elections_candidacy c
            join elections_person p on p.id = c.person_id
            join elections_electorallist el on el.id = c.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            left join elections_electoraldistrict ed on ed.id = el.district_id
            where et.slug = 'eu_parliament' or (et.slug = 'sabor' and e.year >= 2015)"""):
        kind = 'eu' if slug == 'eu_parliament' else 'sabor'
        cands[cid] = (kind, year, pid, list_name, dnum)
        names[pid] = f'{first} {last}'
        stood[kind][year].add(pid)
        rounds[(kind, year)].add(er_id)
    won = set()
    for (kind, year), er_ids in rounds.items():
        if kind == 'sabor' and year not in roster_years:
            for er_id in er_ids:
                won.update(sabor_seat_winner_candidacy_ids(er_id))
    won.update(cid for (cid,) in _rows('select candidacy_id from elections_electedmandate'))
    for cid in won:
        if cid not in cands:
            continue
        kind, year, pid, list_name, dnum = cands[cid]
        party = 'Nacionalne manjine' if kind == 'sabor' and dnum and dnum >= 121 else list_name
        elected[kind][year][pid] = {'party_name': party, 'district': _district(year, dnum) if kind == 'sabor' else None}

    for kind in elected:
        for members in elected[kind].values():
            for pid, m in members.items():
                if m['party_name'] == 'Nacionalne manjine':
                    m['party'], m['label'] = 'MANJINE', 'Nacionalne manjine'
                else:
                    m['party'], m['label'], _ = _map_party(m['party_name'])
                m['name'] = names.get(pid, '')
    return elected, stood


def _pairs(kind, elected, stood):
    years = sorted(set(elected[kind]) | (SABOR_NO_NAMES if kind == 'sabor' else set()))
    out = []
    for prev, year in zip(years, years[1:]):
        if prev in SABOR_NO_NAMES or year in SABOR_NO_NAMES:
            out.append({'year': year, 'previous': prev, 'missing': True})
            continue
        before, now = elected[kind][prev], elected[kind][year]
        full = year in stood[kind]
        counts = {'members': len(before), 'won': 0, 'lost': 0, 'did_not_run': 0, 'not_reelected': 0,
                  'new': len(set(now) - set(before)), 'elected': len(now)}
        by_party, by_district, people = defaultdict(lambda: {'members': 0, 'won': 0}), defaultdict(lambda: {'members': 0, 'won': 0}), []
        for pid, m in before.items():
            if pid in now:
                o = 'won'
            elif not full:
                o = 'not_reelected'
            elif pid in stood[kind][year]:
                o = 'lost'
            else:
                o = 'did_not_run'
            counts[o] += 1
            for bucket in [by_party[(m['party'], m['label'])]] + ([by_district[m['district']]] if m['district'] else []):
                bucket['members'] += 1
                bucket['won'] += o == 'won'
            people.append({'person_id': pid, 'name': m['name'], 'party': m['label'], 'district': m['district'],
                           'outcome': o, 'party_now': now[pid]['label'] if pid in now else None})
        out.append({
            'year': year, 'previous': prev, 'full': full, **counts,
            'by_party': sorted(({'party': p, 'label': l, **v} for (p, l), v in by_party.items()),
                               key=lambda r: (-r['members'], r['label'])),
            'by_district': sorted(({'district': d, **v} for d, v in by_district.items()),
                                  key=lambda r: (r['district'].startswith('XII'), ROMAN.index(r['district'].split(' ')[0]) if r['district'].split(' ')[0] in ROMAN else 99)),
            'people': sorted(people, key=lambda r: (r['outcome'] != 'won', r['party'], r['name'])),
        })
    return out


def _veterans(kind, elected):
    terms = defaultdict(list)
    for year, members in elected[kind].items():
        for pid in members:
            terms[pid].append(year)
    latest = max(elected[kind])
    rows = []
    for pid, years in terms.items():
        if len(years) < 3:
            continue
        years.sort()
        m = elected[kind][years[-1]][pid]
        rows.append({'person_id': pid, 'name': m['name'], 'years': years, 'party': m['label'],
                     'sitting': years[-1] == latest})
    return sorted(rows, key=lambda r: (-len(r['years']), r['years'][0], r['name']))


@app.route('/api/analytics/incumbency/parlament')
@static_cache
def incumbency_parliament():
    elected, stood = _collect()
    return jsonify({
        kind: {'years': sorted(elected[kind]), 'pairs': _pairs(kind, elected, stood),
               'veterans': _veterans(kind, elected),
               'full_years': sorted(stood[kind])}
        for kind in ('sabor', 'eu')
    })
