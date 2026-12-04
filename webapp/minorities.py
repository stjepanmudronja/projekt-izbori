"""Manjinski zastupnici (Analitika): the Sabor's minority seats, 1992-2024.

A voter of a national minority may vote the minority ballot instead of the
general one: 1992 and 1995 in the special units (posebne izborne jedinice),
from 2003 in district XII, one sub-district per minority or group of
minorities (ElectoralDistrict 121-126). Seats: three for the Serb minority
(from 1995), one for each other unit; a seat goes to the candidate with the
most votes, the Serb ones to the three with the most (each Serb voter gives
up to three votes, so their votes outnumber their ballots).

Per minority and election: the unit's printed name, its electorate where
DIP prints one (1992-2016: the minority roll; from 2020 none), ballots and
invalid ballots (the district's own fields: the 1990s reports, and
`write_minority_district_totals` from the district XII files), the
candidates with their votes, and on request where the votes came from, by
town (`/api/analytics/manjine/<group>/<year>/mjesta`).
"""
from collections import defaultdict

from flask import jsonify

from webapp.core import app, db, static_cache
from webapp.meta import name_case
from webapp.places import zagreb_sabor_units

# (key, label, words in the unit's printed name, seats)
GROUPS = [
    ('srpska', 'Srpska', ('srpsk',), 3),
    ('talijanska', 'Talijanska', ('talijan',), 1),
    ('madarska', 'Mađarska', ('mađar', 'madar'), 1),
    ('ceska', 'Češka i slovačka', ('češk', 'cesk'), 1),
    ('ostale1', 'Romska, rusinska, ukrajinska, njemačka, austrijska i dr.', ('romsk', 'rusinsk'), 1),
    ('ostale2', 'Albanska, bošnjačka, crnogorska, makedonska, slovenska', ('albansk',), 1),
]


def _group_of(name):
    low = (name or '').lower()
    return next((key for key, _l, words, _s in GROUPS if any(w in low for w in words)), None)


def _districts():
    """[(district id, election year, number, printed name, group key)] of every Sabor minority unit."""
    rows = db.session.execute(db.text("""
        select ed.id, e.year, ed.number, ed.name, ed.registered_voters, ed.ballots_cast, ed.invalid_ballots
        from elections_electoraldistrict ed
        join elections_election e on e.id = ed.election_id
        join elections_electiontype et on et.id = e.election_type_id
        where et.slug = 'sabor' and ed.number >= 121 order by e.year, ed.number""")).fetchall()
    return [(r, _group_of(r[3])) for r in rows if _group_of(r[3])]


@app.route('/api/analytics/manjine')
@static_cache
def minorities():
    districts = _districts()
    ids = [r[0] for r, _g in districts]
    cands = defaultdict(list)
    for did, list_name, pid, first, last, votes in db.session.execute(db.text("""
            select el.district_id, el.name, p.id, p.first_name, p.last_name, coalesce(sum(lr.votes), 0)
            from elections_electorallist el
            join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
            left join elections_candidacy c on c.electoral_list_id = el.id
            left join elections_person p on p.id = c.person_id
            left join elections_listresult lr on lr.electoral_list_id = el.id
            where el.district_id = any(:ids)
            group by 1, 2, 3, 4, 5"""), {'ids': ids}).fetchall():
        person = name_case(f'{first} {last}') if pid else None
        # 1992/1995 lists carry a party ("HDZ") or "Nezavisni kandidat - NAME";
        # from 2003 the list is the candidate, sometimes with a title
        # ("dr. sc. MILORAD PUPOVAC").
        name = list_name or ''
        label = (name.split(' - ')[0] if ' - ' in name
                 else '' if not pid or (last or '').upper() in name.upper() else name)
        cands[did].append({'person_id': pid, 'name': person or list_name, 'list': label, 'votes': int(votes)})
    seats = {key: s for key, _l, _w, s in GROUPS}
    out = defaultdict(list)
    for (did, year, number, name, reg, cast, invalid), g in districts:
        cs = sorted(cands[did], key=lambda c: -c['votes'])
        total = sum(c['votes'] for c in cs)
        n_seats = 1 if g == 'srpska' and year < 1995 else seats[g]
        for i, c in enumerate(cs):
            c['share'] = round(c['votes'] / total, 4) if total else None
            c['elected'] = i < n_seats and c['votes'] > 0
        out[g].append({'year': year, 'district': name, 'seats': n_seats, 'registered': reg, 'cast': cast,
                       'invalid': invalid, 'votes': total,
                       'turnout': round(cast / reg * 100, 1) if reg and cast else None, 'candidates': cs})
    return jsonify({
        'groups': [{'key': k, 'label': label, 'seats': s} for k, label, _w, s in GROUPS],
        'elections': out,
    })


@app.route('/api/analytics/manjine/<group>/<int:year>/mjesta')
@static_cache(maxsize=200)
def minority_places(group, year):
    """Where one minority's votes came from, per town: Zagreb's Sabor units
    are Grad Zagreb, and votes cast abroad are one row."""
    district = next((r for r, g in _districts() if g == group and r[1] == year), None)
    if not district:
        return jsonify({'error': 'Nema tih izbora.'}), 404
    zagreb = db.session.execute(db.text("select id from elections_municipality where name = 'GRAD ZAGREB'")).scalar()
    units = set(zagreb_sabor_units())
    towns = defaultdict(lambda: {'votes': 0, 'stations': set()})
    names = {}
    for mid, mname, mtype, county, sid, votes in db.session.execute(db.text("""
            select m.id, m.name, m.type, c.name, ps.id, sum(lr.votes)
            from elections_listresult lr
            join elections_electorallist el on el.id = lr.electoral_list_id
            join elections_pollingstation ps on ps.id = lr.polling_station_id
            join elections_municipality m on m.id = ps.municipality_id
            join elections_county c on c.id = m.county_id
            where el.district_id = :d group by 1, 2, 3, 4, 5"""), {'d': district[0]}).fetchall():
        if not votes:
            continue
        abroad = mtype not in ('grad', 'općina') and mid not in units
        key = 'abroad' if abroad else (zagreb if mid in units else mid)
        towns[key]['votes'] += int(votes)
        towns[key]['stations'].add(sid)
        if key not in names:
            names[key] = ('Inozemstvo', '') if abroad else (('GRAD ZAGREB', 'GRAD ZAGREB') if key == zagreb else (mname, county))
    total = sum(t['votes'] for t in towns.values()) or 1
    rows = sorted(({'id': None if k == 'abroad' else k, 'name': names[k][0], 'county': names[k][1],
                    'votes': t['votes'], 'stations': len(t['stations']), 'share': round(t['votes'] / total, 4)}
                   for k, t in towns.items()), key=lambda r: -r['votes'])
    return jsonify({'group': group, 'year': year, 'votes': total, 'towns': len(rows), 'rows': rows})
