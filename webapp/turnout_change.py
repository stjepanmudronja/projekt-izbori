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
from collections import defaultdict

from webapp.municipality_map import MAP_KINDS, _map_party, _map_votes, map_elections
from webapp.models import County

LEVELS = ('muni', 'station')
TOP_PARTIES = 8          # the parties whose votes each place carries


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


def _station_votes(mv):
    """{station id: {party key: votes}} for one election, the map's party
    keys (Sabor's minority districts left out, a separate ballot)."""
    out = defaultdict(lambda: defaultdict(int))
    for sid, name, v in db.session.execute(db.text("""
            select lr.polling_station_id, el.name, sum(lr.votes)
            from elections_listresult lr
            join elections_electorallist el on el.id = lr.electoral_list_id
            left join elections_electoraldistrict ed on ed.id = el.district_id
            where el.election_round_id in :rounds and (ed.number is null or ed.number < 121)
            group by 1, 2"""), {'rounds': tuple(mv['round_ids'])}).fetchall():
        if v:
            out[sid][_map_party(name)[0]] += int(v)
    return out


def _canonical(mv, year):
    """{map party key: its key with renames joined}: a key whose printed name
    the register matches (with Prelasci's aliases, SWITCH_ALIASES) becomes
    'r<registry number>' of the registration or its successor (LINEAGE), so
    2020's "Domovinski pokret Miroslava Škore" is 2024's DP and "Most
    nezavisnih lista" is Most; anything else stays itself."""
    from webapp.common import party_wording_key
    from webapp.models import RegisteredParty
    from webapp.parties import _party_matcher
    from webapp.switchers import LINEAGE, SWITCH_ALIASES
    match = _party_matcher()
    number = {p.id: p.registry_number for p in RegisteredParty.query}
    aliases = {party_wording_key(n): r for n, r in SWITCH_ALIASES.items()}
    out = {}
    for key, fulls in mv['fulls'].items():
        full = max(fulls, key=fulls.get)
        reg = aliases.get(party_wording_key(full))
        if reg is None:
            pid = match(full, year)
            reg = number.get(pid) if pid else None
        out[key] = f'r{LINEAGE.get(reg, reg)}' if reg else key
    return out


def _merged(mv, canon):
    """The election's national votes, per-place votes and labels by canonical key."""
    national = defaultdict(int)
    for k, v in mv['national'].items():
        national[canon.get(k, k)] += v
    votes = {mid: _fold(pv, canon) for mid, pv in mv['votes'].items()}
    labels = {}
    for k, label in mv['labels'].items():
        c = canon.get(k, k)
        if c not in labels or mv['national'].get(k, 0) > mv['national'].get(labels[c][1], 0):
            labels[c] = (label, k)
    return {**mv, 'national': dict(national), 'votes': votes, 'labels': {c: l for c, (l, _k) in labels.items()}}


def _fold(pv, canon):
    out = defaultdict(int)
    for k, v in pv.items():
        out[canon.get(k, k)] += v
    return out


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
    # merge=1: a renamed party is one party (register number and successor).
    merge = request.args.get('merge') == '1'
    if merge:
        cn, co = _canonical(nv, new[1]), _canonical(ov, old[1])
        nv, ov = _merged(nv, cn), _merged(ov, co)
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
    # The largest parties of either election (by their larger national
    # share), with their votes in both — 0 where one did not stand: the map's
    # party keys keep a renamed party apart (2020's Domovinski pokret
    # Miroslava Škore is not 2024's DP), as the data owner wants, unless
    # merge=1 asks for them joined. Each place
    # also carries all its list votes, so the page can say who gained them.
    share = lambda mv, key: mv['national'].get(key, 0) / (sum(mv['national'].values()) or 1)
    keys = sorted(set(nv['national']) | set(ov['national']), key=lambda k: -max(share(nv, k), share(ov, k)))
    keys = [k for k in keys if max(share(nv, k), share(ov, k)) >= 0.01][:TOP_PARTIES]
    if level == 'muni':
        vn, vo = nv['votes'], ov['votes']
    else:
        vn, vo = _station_votes(nv), _station_votes(ov)
        if merge:
            vn = {sid: _fold(pv, cn) for sid, pv in vn.items()}
            vo = {sid: _fold(pv, co) for sid, pv in vo.items()}
    counties = {c.id: c.name for c in County.query}
    rows = []
    for k in both:
        v, b = _pct(now[k][1], now[k][0]), _pct(before[k][1], before[k][0])
        m = real[muni[k]]
        rows.append({'id': k, 'name': label[k], 'muni_id': m.id, 'muni': m.name, 'county_id': m.county_id,
                     'reg': now[k][0], 'base_reg': before[k][0], 'value': v, 'base': b,
                     'change': round(v - b, 1), 'rel': round(v - b - (nat_change or 0), 1),
                     # votes per party in `parties` order, and all list votes: after, before
                     'pv': [vn.get(k, {}).get(p, 0) for p in keys], 'pb': [vo.get(k, {}).get(p, 0) for p in keys],
                     'tv': sum(vn.get(k, {}).values()), 'tb': sum(vo.get(k, {}).values())})
    rows.sort(key=lambda r: -r['change'])
    return jsonify({
        'level': level, 'merge': merge,
        'election': {'kind': new[0], 'year': new[1], 'round': new[2]},
        'base': {'kind': old[0], 'year': old[1], 'round': old[2]},
        'national': {'value': nat_now, 'base': nat_before, 'change': nat_change, 'places': len(rows)},
        'counties': {str(cid): counties[cid] for cid in {r['county_id'] for r in rows} if cid in counties},
        'parties': [{'key': k, 'label': nv['labels'].get(k) or ov['labels'].get(k) or k,
                     'in': [k in ov['national'], k in nv['national']]} for k in keys],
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
