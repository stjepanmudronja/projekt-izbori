"""Koalicije (Analitika): which parties ran together, election by election.

Read off the same list → party links as the party pages (`_party_links`, a
list's comma/line parts matched to the register; the first-named is its
leader) and the round-1 lists of `_party_list_votes`. A coalition is a list
naming two or more register parties; a part the register does not match
(an independent, an unregistered group) is not counted as a partner.

Three scopes:
  national — Sabor (from 1990, its three 1990 chambers as one), Županijski
      dom and the European Parliament: one coalition per party set and
      election, however many districts it ran in;
  local — town and municipal councils and county assemblies: coalitions are
      made town by town, so a pair counts the lists they shared;
  executive — načelnici, gradonačelnici and župani 2009-2025, by the parties
      that nominated the candidate (set_local_nominators, in printed order;
      round 1): a pair counts the candidates they nominated together.

`/api/analytics/coalitions`: the parties with a coalition (for the picker),
each national election's coalitions with their vote share, and the pairs
that ran together most. `/api/analytics/coalitions/<registry number>`: one
party's partners per election, in either scope.
"""
from collections import defaultdict

from flask import jsonify

from webapp.core import app, data_cache, db, static_cache
from webapp.meta import party_case
from webapp.models import RegisteredParty
from webapp.parties import _party_link_tables, _party_list_votes, _party_matcher
from webapp.switchers import LINEAGE

NATIONAL = {'sabor': 'Sabor', 'sabor_dpv': 'Sabor', 'sabor_vo': 'Sabor', 'sabor_vur': 'Sabor',
            'sabor_zupanijski': 'Županijski dom', 'eu_parliament': 'Europski parlament'}
NATIONAL_KIND = {'sabor_dpv': 'sabor', 'sabor_vo': 'sabor', 'sabor_vur': 'sabor'}
LOCAL = {'vijeca': 'Gradska i općinska vijeća', 'local_county_assembly': 'Županijske skupštine'}
EXECUTIVE = {'gradonacelnici': 'Načelnici i gradonačelnici', 'zupani': 'Župani'}
EXEC_KIND = {'local_mayor': 'gradonacelnici', 'local_city_mayor': 'gradonacelnici', 'local_county_prefect': 'zupani'}
KIND_ORDER = ['sabor', 'sabor_zupanijski', 'eu_parliament', 'vijeca', 'local_county_assembly', 'gradonacelnici', 'zupani']
SCOPES = ('national', 'local', 'executive')

_COAL = data_cache({})


def _tables():
    """(coalitions, parties): every round-1 list naming two or more register
    parties as {'kind', 'year', 'scope', 'parties' (registry numbers, leader
    first), 'votes', 'total', 'name'}, and {registry number: label, name}.
    A predecessor registration counts as its successor (SKH-SDP → SDP)."""
    if 'v' in _COAL:
        return _COAL['v']
    reg = {p.id: p for p in RegisteredParty.query.all()}
    num = lambda pid: LINEAGE.get(reg[pid].registry_number, reg[pid].registry_number)
    links, _printed, _ran_as, position = _party_link_tables()
    by_list = defaultdict(list)
    for pid, party_links in links.items():
        for lid, _role in party_links:
            by_list[lid].append((position[(pid, lid)], pid))
    lists, totals = _party_list_votes()
    out = []
    for lid, parts in by_list.items():
        info = lists.get(lid)
        if not info or info['round'] != 1:
            continue
        parties = []
        for _pos, pid in sorted(parts):          # as the list's name prints them
            n = num(pid)
            if n not in parties:
                parties.append(n)
        if len(parties) < 2:
            continue
        kind = NATIONAL_KIND.get(info['slug'], info['slug'])
        if kind not in NATIONAL and kind not in LOCAL:
            continue
        out.append({'kind': kind, 'year': info['year'], 'scope': 'national' if kind in NATIONAL else 'local',
                    'parties': parties, 'votes': info['votes'], 'round_id': info['round_id'],
                    'total': totals.get(info['round_id'], 0), 'name': info['name'].split('\n', 1)[0]})
    # Executive races: the nominating parties of each round-1 candidate.
    match = _party_matcher()
    for slug, year, names in db.session.execute(db.text("""
            select et.slug, e.year, string_agg(pa.name, E'\n' order by lp.id)
            from elections_electorallist el
            join elections_electorallist_parties lp on lp.electorallist_id = el.id
            join elections_party pa on pa.id = lp.party_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where et.slug in :slugs and er.round_number = 1
            group by el.id, et.slug, e.year"""), {'slugs': tuple(EXEC_KIND)}):
        parties = []
        for name in names.split('\n'):
            pid = match(name, year)
            if pid and num(pid) not in parties:
                parties.append(num(pid))
        if len(parties) >= 2:
            out.append({'kind': EXEC_KIND[slug], 'year': year, 'scope': 'executive', 'parties': parties,
                        'votes': 0, 'round_id': None, 'total': 0, 'name': names.replace('\n', ', ')})
    numbers = {n for c in out for n in c['parties']}
    by_number = {p.registry_number: p for p in reg.values()}
    labels = {n: {'label': by_number[n].short_name or party_case(by_number[n].name),
                  'name': party_case(by_number[n].name)} for n in numbers if n in by_number}
    _COAL['v'] = (out, labels)
    return _COAL['v']


def _election_key(c):
    return f"{c['kind']}:{c['year']}"


@app.route('/api/analytics/coalitions')
@static_cache
def coalitions():
    rows, labels = _tables()
    # National: one coalition per party set and election; its votes summed
    # over the districts, its share of the election's list votes (the 1990
    # chambers each have their own ballot, so their share is the best one).
    national = defaultdict(lambda: {'votes': 0, 'units': 0, 'rounds': set()})
    totals = defaultdict(dict)
    for c in rows:
        if c['scope'] != 'national':
            continue
        key = (_election_key(c), tuple(c['parties']))
        n = national[key]
        n['votes'] += c['votes']
        n['units'] += 1
        n['rounds'].add(c['round_id'])
        totals[_election_key(c)][c['round_id']] = c['total']
    elections = defaultdict(list)
    for (ek, parties), n in national.items():
        total = sum(totals[ek][r] for r in n['rounds'])
        elections[ek].append({'parties': list(parties), 'votes': n['votes'], 'units': n['units'],
                              'share': round(n['votes'] / total, 4) if total else None})
    for ek in elections:
        elections[ek].sort(key=lambda c: -c['votes'])
    # Pairs: national elections together, local lists together.
    pairs = defaultdict(lambda: {'national': set(), 'local': 0, 'executive': 0})
    count = defaultdict(lambda: {'national': set(), 'local': 0, 'executive': 0, 'partners': set()})
    for c in rows:
        ps = c['parties']
        for i, a in enumerate(ps):
            p = count[a]
            p['partners'].update(x for x in ps if x != a)
            if c['scope'] == 'national':
                p['national'].add(_election_key(c))
            else:
                p[c['scope']] += 1
            for b in ps[i + 1:]:
                k = tuple(sorted((a, b)))
                if c['scope'] == 'national':
                    pairs[k]['national'].add(_election_key(c))
                else:
                    pairs[k][c['scope']] += 1
    top = sorted(pairs.items(), key=lambda kv: (-len(kv[1]['national']), -kv[1]['local'] - kv[1]['executive']))
    return jsonify({
        'labels': {str(n): v for n, v in labels.items()},
        'kinds': {**{k: v for k, v in NATIONAL.items() if k not in NATIONAL_KIND}, **LOCAL, **EXECUTIVE},
        'elections': [{'key': ek, 'kind': ek.split(':')[0], 'year': int(ek.split(':')[1]), 'coalitions': cs}
                      for ek, cs in sorted(elections.items(), key=lambda kv: (int(kv[0].split(':')[1]),
                                                                              KIND_ORDER.index(kv[0].split(':')[0])))],
        'parties': sorted(({'registry_number': n, 'national': len(v['national']), 'local': v['local'],
                            'executive': v['executive'], 'partners': len(v['partners'])}
                           for n, v in count.items() if n in labels),
                          key=lambda p: (-p['national'] - (p['local'] + p['executive']) / 20,
                                         labels[p['registry_number']]['label'])),
        'pairs': [{'parties': list(k), 'national': sorted(v['national'], key=lambda e: int(e.split(':')[1])),
                   'local': v['local'], 'executive': v['executive']} for k, v in top[:40]],
    })


@app.route('/api/analytics/coalitions/<int:registry_number>')
@static_cache(maxsize=200)
def party_coalitions(registry_number):
    """One party's partners: per scope, the elections it ran in coalition
    (columns, oldest first) and per partner the lists they shared there
    (`cells`: election key -> lists, and how many of them this party led)."""
    rows, labels = _tables()
    number = LINEAGE.get(registry_number, registry_number)
    out = {}
    for scope in SCOPES:
        cells = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        mine = defaultdict(lambda: [0, 0])          # election -> [coalition lists, of them led]
        for c in rows:
            if c['scope'] != scope or number not in c['parties']:
                continue
            ek = _election_key(c)
            led = c['parties'][0] == number
            mine[ek][0] += 1
            mine[ek][1] += led
            for p in c['parties']:
                if p != number:
                    cells[p][ek][0] += 1
                    cells[p][ek][1] += led
        keys = sorted(mine, key=lambda e: (int(e.split(':')[1]), KIND_ORDER.index(e.split(':')[0])))
        partners = sorted(cells, key=lambda p: (-len(cells[p]), -sum(v[0] for v in cells[p].values()),
                                                 labels.get(p, {}).get('label', '')))
        out[scope] = {
            'elections': [{'key': k, 'kind': k.split(':')[0], 'year': int(k.split(':')[1]),
                           'lists': mine[k][0], 'led': mine[k][1]} for k in keys],
            'partners': [{'registry_number': p, 'cells': {k: v for k, v in cells[p].items()}} for p in partners],
        }
    return jsonify({'registry_number': number, 'lineage': number != registry_number,
                    'labels': {str(n): v for n, v in labels.items()}, **out})
