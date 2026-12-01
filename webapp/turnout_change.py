"""Promjena izlaznosti (Analitika): where turnout changed most between two
elections, and which places' turnout moves most across elections.

The elections are the map's (`MAP_KINDS`, `map_elections`: Sabor,
presidential, European Parliament, town and municipal councils, each round
with results in real towns), and a town's turnout is the map's
(`_map_votes`): its stations summed, Zagreb's Sabor units counted as Grad
Zagreb, summaries and voting abroad left out.

`/api/analytics/turnout-change` compares two elections, per town or per
polling station. A station is the same station in both when it is the same
row: `rekey_stations` keeps one row per place, so a renumbered station still
matches and a moved one does not. Per place: turnout before and after, the
change in percentage points, the change against the country's (`rel`: the
national swing taken out), and both electorates, since a big jump in
registered voters says the register or the station's area changed, not the
voters' habits.

`/api/analytics/turnout-volatility` takes one kind's round-1 elections and
per town its turnout against the country's in each (`rel`), their mean
(always above or below the country) and spread (how much it moves).
"""
from statistics import mean, pstdev

from flask import jsonify, request

from webapp.core import app, db, static_cache
from webapp.municipality_map import MAP_KINDS, _map_votes, map_elections
from webapp.models import County

LEVELS = ('muni', 'station')


def _pct(cast, reg):
    return round(cast / reg * 100, 2) if reg else None


def _stations(mv):
    """{station id: (registered, cast, municipality id, label)} for the real
    stations (not a town's summary) of one election (`_map_votes` result),
    their town as the map counts it (a Zagreb Sabor unit's are Grad Zagreb's)."""
    rows = db.session.execute(db.text("""
        select ps.id, ps.municipality_id, ps.number, coalesce(nullif(ps.location, ''), ps.name, ''),
               sum(t.registered_voters + t.minority_registered), sum(t.ballots_cast + t.minority_cast)
        from elections_turnoutdata t
        join elections_pollingstation ps on ps.id = t.polling_station_id
        where t.election_round_id in :rounds and coalesce(ps.location, '') not ilike 'sažetak%'
        group by 1, 2, 3, 4"""), {'rounds': tuple(mv['round_ids'])}).fetchall()
    return {sid: (int(reg or 0), int(cast or 0), mv['muni_of'](mid), f'{num}. {loc}'.strip())
            for sid, mid, num, loc, reg, cast in rows if reg and mv['muni_of'](mid) in mv['real']}


def _election(prefix):
    a = request.args
    kind, year, rnd = a.get(f'{prefix}kind'), a.get(f'{prefix}year', type=int), a.get(f'{prefix}round', 1, type=int)
    if kind not in MAP_KINDS or not year:
        return None
    return kind, year, rnd


@app.route('/api/analytics/turnout-change')
@static_cache(maxsize=200)
def turnout_change():
    new, old = _election(''), _election('base_')
    level = request.args.get('level', 'muni')
    if not new or not old or level not in LEVELS:
        return jsonify({'error': 'Nepoznati izbori.'}), 400
    nv, ov = _map_votes(*new), _map_votes(*old)
    if nv is None or ov is None:
        return jsonify({'error': 'Nema tih izbora.'}), 404
    real = nv['real']
    if level == 'muni':
        now, before = nv['turnout'], ov['turnout']
        label = {mid: real[mid].name for mid in real}
        muni = {mid: mid for mid in real}
    else:
        sn, so = _stations(nv), _stations(ov)
        now = {k: v[:2] for k, v in sn.items()}
        before = {k: v[:2] for k, v in so.items()}
        label = {k: v[3] for k, v in {**so, **sn}.items()}
        muni = {k: v[2] for k, v in {**so, **sn}.items()}
    both = [k for k in set(now) & set(before) if now[k][0] and before[k][0] and muni[k] in real]
    # The country's change over the places compared, so a place is measured
    # against the same ground.
    reg_n, cast_n = sum(now[k][0] for k in both), sum(now[k][1] for k in both)
    reg_b, cast_b = sum(before[k][0] for k in both), sum(before[k][1] for k in both)
    nat_now, nat_before = _pct(cast_n, reg_n), _pct(cast_b, reg_b)
    nat_change = round(nat_now - nat_before, 2) if nat_now is not None and nat_before is not None else None
    counties = {c.id: c.name for c in County.query}
    rows = []
    for k in both:
        v, b = _pct(now[k][1], now[k][0]), _pct(before[k][1], before[k][0])
        m = real[muni[k]]
        rows.append({'id': k, 'name': label[k], 'muni_id': m.id, 'muni': m.name, 'county_id': m.county_id,
                     'reg': now[k][0], 'base_reg': before[k][0], 'value': v, 'base': b,
                     'change': round(v - b, 1), 'rel': round(v - b - (nat_change or 0), 1)})
    rows.sort(key=lambda r: -r['change'])
    return jsonify({
        'level': level,
        'election': {'kind': new[0], 'year': new[1], 'round': new[2]},
        'base': {'kind': old[0], 'year': old[1], 'round': old[2]},
        'national': {'value': nat_now, 'base': nat_before, 'change': nat_change, 'places': len(rows)},
        'counties': {str(cid): counties[cid] for cid in {r['county_id'] for r in rows} if cid in counties},
        'rows': rows,
    })


@app.route('/api/analytics/turnout-volatility')
@static_cache
def turnout_volatility():
    kind = request.args.get('kind', 'sabor')
    if kind not in MAP_KINDS:
        return jsonify({'error': 'Nepoznata vrsta izbora.'}), 400
    spec = next((k for k in map_elections().get_json() if k['kind'] == kind), None)
    years = [y['year'] for y in spec['years'] if 1 in y['rounds']] if spec else []
    series, national, real = {}, [], {}
    for year in years:
        mv = _map_votes(kind, year, 1)
        if mv is None:
            continue
        real.update(mv['real'])
        t = mv['turnout']
        reg, cast = sum(r for r, _c in t.values()), sum(c for _r, c in t.values())
        nat = _pct(cast, reg)
        national.append({'year': year, 'value': nat})
        for mid, (r, c) in t.items():
            if r:
                series.setdefault(mid, {})[year] = round(_pct(c, r) - nat, 1)
    counties = {c.id: c.name for c in County.query}
    rows = []
    for mid, s in series.items():
        if len(s) < 3 or mid not in real:
            continue
        rel = list(s.values())
        rows.append({'id': mid, 'name': real[mid].name, 'county_id': real[mid].county_id,
                     'rel': s, 'mean': round(mean(rel), 1), 'spread': round(pstdev(rel), 1),
                     'span': round(max(rel) - min(rel), 1), 'elections': len(rel)})
    return jsonify({
        'kind': kind, 'label': MAP_KINDS[kind]['label'], 'years': [n['year'] for n in national],
        'national': national,
        'counties': {str(cid): counties[cid] for cid in {r['county_id'] for r in rows} if cid in counties},
        'rows': rows,
    })
