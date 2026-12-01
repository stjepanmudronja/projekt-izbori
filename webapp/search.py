"""The top bar's search box: politicians, places and parties in one list
(`/api/search/all?q=`, static/js/search.js).

Every word of the query must appear in the name (any order, diacritics and
case ignored: "milanovic zoran" finds Zoran Milanović). Within each group an
exact name comes first, then a name starting with the query, then the rest
by weight: a politician's candidacies and Sabor seats, a party's elections.
"""
from flask import jsonify, request

from elections.importers.name_utils import normalize_person_name as fold
from webapp.common import person_labels
from webapp.core import app, data_cache, db
from webapp.models import Person
from webapp.parties import parties_list
from webapp.places import zagreb_sabor_units

LIMITS = {'people': 8, 'places': 6, 'parties': 6}
_PLACES = data_cache({})


def _places():
    """[(folded name, id, name, county)], the places a town page exists for:
    the municipality pickers' list (no Sabor-only Zagreb units, no summaries)."""
    if 'v' not in _PLACES:
        rows = db.session.execute(db.text("""
            select m.id, m.name, c.name from elections_municipality m
            join elections_county c on c.id = m.county_id
            where (c.code < '90' or c.code is null) and m.name not like '%IZBORNA JEDINICA%'
              and m.name not ilike '%sažetak%' and m.id <> all(:zg)"""), {'zg': list(zagreb_sabor_units()) or [0]}).fetchall()
        _PLACES['v'] = [(fold(name), pid, name, county) for pid, name, county in rows]
    return _PLACES['v']


def _rank(folded, q):
    # The whole name, its start, the start of a later word, anywhere.
    return 0 if folded == q else 1 if folded.startswith(q) else 2 if f' {q}' in folded else 3


@app.route('/api/search/all')
def search_all():
    q = fold(request.args.get('q', ''))
    words = q.split()
    if len(q) < 2:
        return jsonify({'people': [], 'places': [], 'parties': []})

    where = ' and '.join(f'p.normalized_name like :w{i}' for i in range(len(words)))
    rows = db.session.execute(db.text(f"""
        select p.id, p.first_name, p.last_name, p.normalized_name,
               (select count(*) from elections_candidacy c where c.person_id = p.id)
             + (select count(*) from elections_parliamentmember m where m.person_id = p.id) weight
        from elections_person p where {where}
        order by (p.normalized_name = :q) desc, (p.normalized_name like :prefix) desc, weight desc, p.last_name, p.first_name
        limit :n"""), {**{f'w{i}': f'%{w}%' for i, w in enumerate(words)}, 'q': q, 'prefix': f'{q}%',
                      'n': LIMITS['people']}).fetchall()
    labels = person_labels(Person.query.filter(Person.id.in_([r[0] for r in rows])).all()) if rows else {}
    people = [{'id': pid, 'name': f'{first} {last}'.strip(), 'label': labels.get(pid, ''), 'weight': weight}
              for pid, first, last, _n, weight in rows]

    places = sorted((p for p in _places() if all(w in p[0] for w in words)),
                    key=lambda p: (_rank(p[0], q), p[0]))[:LIMITS['places']]

    parties = []
    for p in parties_list().get_json():
        names = [fold(p['short_name'] or ''), fold(p['name'])]
        if any(n and all(w in n for w in words) for n in names):
            parties.append((min(_rank(n, q) for n in names if n), -p['elections'], p))
    parties.sort(key=lambda x: (x[0], x[1], x[2]['name']))

    return jsonify({
        'people': people,
        'places': [{'id': pid, 'name': name, 'county': county} for _f, pid, name, county in places],
        'parties': [{'registry_number': p['registry_number'], 'name': p['name'], 'short_name': p['short_name'],
                     'status': p['status'], 'elections': p['elections']} for _r, _e, p in parties[:LIMITS['parties']]],
    })
