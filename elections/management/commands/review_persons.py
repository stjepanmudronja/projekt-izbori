"""A local page for deciding the duplicate-person cases.

    python manage.py review_persons            # http://127.0.0.1:5055
    python manage.py review_persons --apply    # run the merges and splits

The page lists what `merge_person_aliases --suggest` (two names that may be
one person) and `split_persons --suggest` (one name that may be several
people) find, with each person's records side by side. Every click saves
at once to elections/person_review.json (see elections/person_review.py),
which both commands read on every run, so the decisions survive a
re-import like KNOWN_ALIASES and KNOWN_DISTINCT do. Decided cases drop out
of the page and of `--suggest`.

The server listens on 127.0.0.1 only and is not part of the site.
"""
import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from elections.models import Candidacy, ListHolder, ParliamentMember
from elections.person_review import gemini_hints, gemini_merge_hints, reviewed, save

from .merge_person_aliases import Command as Merge, keeps_short, pair_key
from .split_persons import Command as Split, case_key, list_place, list_rows

SECTION_KEYS = ['diff', 'same_party', 'residence', 'counties', 'places', 'gap', 'districts']
SECTION_TITLES = {
    'diff': 'Isti krug, različite stranke',
    'same_party': 'Isti krug, ista stranka u dvije jedinice',
    'residence': '1990.: različita mjesta stanovanja',
    'counties': 'Različite županije',
    'places': 'Različita mjesta u jednoj županiji',
    'gap': 'Razmak od 15 i više godina',
    'districts': 'Sabor: različite izborne jedinice',
}


def _geography(rows):
    """Where a person's records are, for the card's summary: [[kind, [[name,
    [years]]]]], each list in order of first appearance."""
    geo = Split.geography(rows)
    return [[kind, [[name, sorted(years)] for name, years in sorted(geo[kind].items(), key=lambda kv: min(kv[1]))]]
            for kind in ('counties', 'towns', 'sabor') if geo[kind]]

BODY_NAMES = {'council': 'općinsko/gradsko vijeće', 'assembly': 'županijska skupština'}


def _candidacy(c):
    el = c.electoral_list
    er = el.election_round
    slug = er.election.election_type.slug
    return {
        'slug': slug, 'year': er.election.year, 'round': er.round_number,
        'district': el.district.number if el.district else None,
        'where': Split._where(el) if el.district else '',
        # The nominators where known, else the list's printed name whole
        # (Split._party cuts it at the first comma, for grouping).
        'position': c.position_on_list,
        'party': (Split._party(c) if el.parties.exists() else el.name.split('\n', 1)[0])[:100],
        'residence': c.residence or '', 'list': el.name.split('\n', 1)[0][:120],
        'prefix': el.name[:40],
    }


def _list_row(row):
    """A council or assembly list row, shaped as `_candidacy` shapes a candidacy;
    its district is the town's or county's key, as split selectors expect."""
    el = row.electoral_list
    er = el.election_round
    place = list_place(row)
    name = el.name.split('\n', 1)[0]
    holder = isinstance(row, ListHolder)
    return {
        'kind': 'holder' if holder else 'list',
        'slug': er.election.election_type.slug, 'year': er.election.year, 'round': er.round_number,
        'district': place.pk, 'where': place.name, 'position': None if holder else row.position,
        'party': name[:100], 'residence': '', 'list': name[:120], 'prefix': el.name[:40],
    }


def _record(row):
    return _candidacy(row) if isinstance(row, Candidacy) else _list_row(row)


def _records(person):
    """Everything a person row holds, as lines for the merge cards."""
    out = [dict(_candidacy(c), kind='candidacy') for c in (
        Candidacy.objects.filter(person=person)
        .select_related('electoral_list__district', 'electoral_list__election_round__election__election_type')
        .prefetch_related('electoral_list__parties'))]
    for m in ParliamentMember.objects.filter(person=person).select_related('election__election_type'):
        out.append({'kind': 'roster', 'slug': m.election.election_type.slug, 'year': m.election.year,
                    'party': m.party})
    out += [_list_row(row) for row in list_rows(person=person)]
    out.sort(key=lambda r: (r['year'], r['slug'], r.get('round') or 0))
    return out


def build():
    merges, merge_hints = [], gemini_merge_hints()
    for short, long, overlap, same_race, races, same_place in Merge.candidate_pairs():
        merges.append({
            'key': pair_key(Merge._name(short), Merge._name(long)),
            'gemini': merge_hints.get(pair_key(Merge._name(short), Merge._name(long))),
            'short': {'id': short.pk, 'name': Merge._name(short), 'records': _records(short)},
            'long': {'id': long.pk, 'name': Merge._name(long), 'records': _records(long)},
            'keep': Merge._name(short if keeps_short(short, long) else long),
            'overlap': [f'{BODY_NAMES.get(s, s)} {y}' for s, y in overlap],
            'same_race': [races[k] for k in same_race],
            'same_place': [p.replace('(council)', '(vijeće)').replace('(assembly)', '(skupština)') for p in same_place],
        })
    sections, by_person = Split.cases()
    splits, hints = [], gemini_hints()
    for (title, persons), key in zip(sections, SECTION_KEYS):
        for person in persons:
            splits.append({
                'key': case_key(person), 'section': key, 'id': person.pk,
                'name': Split._name(person), 'label': person.disambiguation,
                'gemini': hints.get(case_key(person)),
                'geo': _geography(by_person[person]),
                'candidacies': [_record(c) for c in by_person[person]],
            })
    # Within a section, the cases Gemini found something about come first.
    rank = {'RAZLIČITE': 0, 'ISTA': 0, 'DJELOMIČNO': 1}
    splits.sort(key=lambda c: rank.get((c['gemini'] or {}).get('verdict'), 2))
    return {'merges': merges, 'splits': splits, 'sections': [[k, SECTION_TITLES[k]] for k in SECTION_KEYS]}


class Command(BaseCommand):
    help = 'Serve a local page for deciding duplicate-person cases (merges and splits)'

    def add_arguments(self, parser):
        parser.add_argument('--port', type=int, default=5055)
        parser.add_argument('--apply', action='store_true',
                            help='Run merge_person_aliases and split_persons, which apply the decisions')

    def handle(self, *args, **options):
        if options['apply']:
            call_command('merge_person_aliases', stdout=self.stdout)
            call_command('split_persons', stdout=self.stdout)
            self.stdout.write('Now clear the site caches (restart the Flask app) to see the change.')
            return
        self.stdout.write('Reading the cases...')
        state = {'data': build()}
        cmd = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype='application/json'):
                body = body.encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', f'{ctype}; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == '/':
                    self._send(200, PAGE, 'text/html')
                elif self.path == '/data':
                    self._send(200, json.dumps({**state['data'], 'decided': reviewed()}, ensure_ascii=False))
                else:
                    self._send(404, '{}')

            def do_POST(self):
                # Same-origin only: a page elsewhere cannot write decisions.
                origin = self.headers.get('Origin')
                if self.path != '/decide' or (origin and origin != f'http://127.0.0.1:{options["port"]}'):
                    self._send(403, '{}')
                    return
                d = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)))
                kind, key = d['kind'], d['key']
                if kind not in ('merges', 'splits') or not isinstance(key, str):
                    self._send(400, '{}')
                    return
                data = reviewed()
                if d.get('decision'):
                    entry = {'decision': d['decision'], 'note': (d.get('note') or '').strip(),
                             'date': date.today().isoformat()}
                    if kind == 'splits' and d['decision'] == 'split':
                        entry['name'] = str(d.get('name') or '')
                        entry['groups'] = [{'label': g['label'].strip(),
                                            'selectors': [list(s) for s in g['selectors']]}
                                           for g in d.get('groups', []) if g.get('label') and g.get('selectors')]
                        if not entry['groups']:
                            self._send(400, json.dumps({'error': 'no groups'}))
                            return
                    data[kind][key] = entry
                else:
                    data[kind].pop(key, None)                     # undo
                save(data)
                cmd.stdout.write(f'  {kind} {key}: {d.get("decision") or "undone"}')
                self._send(200, json.dumps({'ok': True}))

        close_old_connections()
        server = ThreadingHTTPServer(('127.0.0.1', options['port']), Handler)
        self.stdout.write(self.style.SUCCESS(
            f'{len(state["data"]["merges"])} merge and {len(state["data"]["splits"])} split cases: '
            f'http://127.0.0.1:{options["port"]}  (Ctrl+C to stop; then `manage.py review_persons --apply`)'))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


PAGE = r'''<!doctype html>
<html lang="hr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pregled osoba · Projekt Izbori</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<style>
body { background: #f0f2f5; }
.case { background: #fff; border-radius: 10px; border: 1px solid #e3e6ea; padding: .9rem 1rem; margin-bottom: .8rem; }
.case.done { opacity: .55; }
.rec { font-size: .8rem; font-variant-numeric: tabular-nums; padding: .1rem 0; border-bottom: 1px dashed #eee; }
.rec .y { font-weight: 600; display: inline-block; min-width: 3.2rem; }
.flag { font-size: .8rem; border-radius: 6px; padding: .15rem .5rem; display: inline-block; margin: .15rem .3rem .15rem 0; }
.flag.bad { background: #fde8e8; color: #9b1c1c; }
.flag.good { background: #e6f4ea; color: #1e7e34; }
.grp-1 { border-left: 4px solid #2b6cb0; } .grp-2 { border-left: 4px solid #d97706; } .grp-3 { border-left: 4px solid #7c3aed; }
.cand { font-size: .8rem; padding: .15rem .4rem; margin-bottom: 2px; background: #fafbfc; }
.cand select { width: auto; display: inline-block; font-size: .75rem; padding: 0 1.6rem 0 .4rem; }
.gemini { font-size: .8rem; background: #eef4ff; border-radius: 6px; padding: .35rem .6rem; margin-bottom: .4rem; overflow-wrap: anywhere; }
.sticky-top { background: #f0f2f5; }
.geo { font-size: .8rem; margin-bottom: .4rem; }
.geo .chip { display: inline-block; background: #f3f4f6; border-radius: 6px; padding: .05rem .45rem; margin: .1rem .25rem .1rem 0; }
.geo.many .chip { background: #fff4e5; }
</style></head><body>
<div class="container py-3" style="max-width: 1100px;">
  <div class="sticky-top py-2">
    <h4 class="fw-bold mb-1">Pregled osoba</h4>
    <p class="small text-muted mb-2">Svaka odluka sprema se odmah u <code>elections/person_review.json</code>. Kad završiš: <code>python manage.py review_persons --apply</code>, pa ponovno pokreni stranicu.</p>
    <ul class="nav nav-pills small" id="tabs"></ul>
  </div>
  <div id="list" class="mt-2"></div>
  <div class="text-center my-3" id="more"></div>
</div>
<script>
const KIND = { presidential: 'Predsjednik', sabor: 'Sabor', sabor_dpv: 'Sabor DPV', sabor_vo: 'Sabor VO', sabor_vur: 'Sabor VUR',
  sabor_zupanijski: 'Žup. dom', eu_parliament: 'EP', local_mayor: 'načelnik', local_city_mayor: 'gradonačelnik',
  local_county_prefect: 'župan', local_deputy_mayor: 'zamj. načelnika', local_deputy_city_mayor: 'zamj. gradonačelnika',
  local_deputy_county_prefect: 'zamj. župana', local_city_council: 'gradsko vijeće', local_municipal_council: 'općinsko vijeće',
  local_county_assembly: 'žup. skupština', local_council_ward: 'vijeće (jedinica)', local_county_assembly_ward: 'skupština (jedinica)',
  local_kotar_assembly: 'kotar' };
const S = { data: null, decided: null, tab: 'merge', shown: 40 };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function load() {
  const d = await fetch('/data').then(r => r.json());
  S.data = d; S.decided = d.decided;
  render();
}
async function decide(kind, key, body) {
  const r = await fetch('/decide', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind, key, ...body }) });
  if (!r.ok) { alert('Nije spremljeno.'); return false; }
  if (body.decision) S.decided[kind][key] = body; else delete S.decided[kind][key];
  return true;
}

function recHtml(r) {
  const k = KIND[r.slug] || r.slug;
  if (r.kind === 'roster') return `<div class="rec"><span class="y">${r.year}.</span> ${k} · popis zastupnika <span class="text-muted">${esc(r.party)}</span></div>`;
  if (r.kind === 'holder') return `<div class="rec"><span class="y">${r.year}.</span> ${k} · nositelj liste, ${esc(r.where)} <span class="text-muted">${esc(r.list)}</span></div>`;
  return `<div class="rec"><span class="y">${r.year}.</span> ${k}${r.round > 1 ? ' (2. krug)' : ''} · ${esc(r.where)}${r.position ? ` #${r.position}` : ''}
    <span class="text-muted">${esc(r.party)}</span>${r.residence ? ` <span class="badge text-bg-light border">${esc(r.residence)}</span>` : ''}</div>`;
}

function tabs() {
  const open = (kind, list) => list.filter(c => !S.decided[kind][c.key]).length;
  const t = [['merge', `Spajanje (${open('merges', S.data.merges)})`]].concat(
    S.data.sections.map(([k, title]) => [k, `${title} (${open('splits', S.data.splits.filter(c => c.section === k))})`]));
  document.getElementById('tabs').innerHTML = t.map(([k, label]) =>
    `<li class="nav-item"><a href="#" class="nav-link${S.tab === k ? ' active' : ''}" data-tab="${k}">${esc(label)}</a></li>`).join('');
}

function mergeCard(c) {
  const d = S.decided.merges[c.key];
  const flags = c.overlap.map(o => `<span class="flag bad">oboje na istim izborima: ${esc(o)}</span>`).join('')
    + c.same_race.map(o => `<span class="flag good">ista lokalna utrka: ${esc(o)}</span>`).join('')
    + c.same_place.map(o => `<span class="flag good">isto mjesto: ${esc(o)}</span>`).join('');
  const side = p => `<div class="col-md-6"><div class="fw-bold">${esc(p.name)} <span class="text-muted small">id ${p.id}</span></div>${p.records.map(recHtml).join('') || '<div class="rec text-muted">bez zapisa</div>'}</div>`;
  return `<div class="case${d ? ' done' : ''}" data-kind="merges" data-key="${esc(c.key)}">
    <div class="mb-1">${flags}</div>
    ${geminiHtml(c.gemini)}
    <div class="row g-3">${side(c.short)}${side(c.long)}</div>
    ${actions('merges', d, [['same', `Ista osoba (spoji u: ${esc(c.keep)})`, 'success'], ['different', 'Različite osobe', 'secondary']])}
  </div>`;
}

// Gemini's answer: a hint with its sources, never a decision.
const GEMINI_CHECK = { pdf: ' (PDF, nije otvoren)', noname: ' (ime nije nađeno na stranici)', closed: ' (izvor se nije dao otvoriti)' };
function geminiHtml(g) {
  if (!g) return '';
  const links = g.sources.filter(s => /^https?:\/\//.test(s.url)).map(s =>
    `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(new URL(s.url).hostname.replace(/^www\./, ''))}</a>${GEMINI_CHECK[s.check] || ''}`).join(', ');
  return `<div class="gemini"><b>Gemini: ${esc(g.verdict.toLowerCase())}</b>${g.note ? ` · ${esc(g.note)}` : ''}${links ? `<br>Izvori: ${links}` : ''}</div>`;
}

// Where the person's records are: counties, towns and Sabor districts with
// their years; a row with more than one entry is highlighted.
const GEO_NAMES = { counties: 'Županije', towns: 'Mjesta', sabor: 'Saborske IJ' };
function geoHtml(geo) {
  return (geo || []).map(([kind, items]) => `<div class="geo${items.length > 1 ? ' many' : ''}"><b>${GEO_NAMES[kind]}:</b>
    ${items.map(([name, years]) => `<span class="chip">${esc(kind === 'sabor' ? `${name}. IJ` : name)} <span class="text-muted">${years.join(', ')}</span></span>`).join('')}</div>`).join('');
}

function splitCard(c) {
  const d = S.decided.splits[c.key];
  const rows = c.candidacies.map((r, i) => `<div class="cand grp-1" data-i="${i}">
      <select class="form-select form-select-sm me-2" data-grp>${[1, 2, 3].map(g => `<option value="${g}">osoba ${g}</option>`).join('')}</select>
      ${recHtml(r).replace(/^<div class="rec">|<\/div>$/g, '')}</div>`).join('');
  return `<div class="case${d ? ' done' : ''}" data-kind="splits" data-key="${esc(c.key)}">
    <div class="fw-bold mb-1">${esc(c.name)}${c.label ? ` <span class="text-muted">(${esc(c.label)})</span>` : ''} <span class="text-muted small">id ${c.id}</span></div>
    ${geminiHtml(c.gemini)}
    ${geoHtml(c.geo)}
    <div class="small text-muted mb-1">Razvrstaj nastupe po osobama: osoba 1 ostaje pod ovim imenom, ostale dobivaju oznaku (mjesto i godina).</div>
    ${rows}
    <div class="row g-2 mt-1 labels"></div>
    ${actions('splits', d, [['split', 'Razdvoji', 'warning'], ['same', 'Ista osoba', 'success']])}
  </div>`;
}

function actions(kind, d, buttons) {
  if (d) return `<div class="mt-2 small"><b>${d.decision === 'same' ? 'Ista osoba' : d.decision === 'different' ? 'Različite osobe' : 'Razdvojeno'}</b>${d.note ? ` · ${esc(d.note)}` : ''}
    <a href="#" class="ms-2" data-undo>poništi</a></div>`;
  return `<div class="d-flex flex-wrap gap-2 align-items-center mt-2">
    ${buttons.map(([v, label, color]) => `<button class="btn btn-sm btn-${color}" data-decide="${v}">${label}</button>`).join('')}
    <input class="form-control form-control-sm" style="max-width: 22rem;" placeholder="napomena (dokaz), nije obavezno" data-note>
  </div>`;
}

// The label a group gets by default: the place and year of its first race.
function suggestLabel(cands) {
  const c = cands[0];
  return `${c.where && !/^d\d+$/.test(c.where) ? c.where.replace(/,.*$/, '') : (c.party || '').replace(/^predlagatelji: /, '').slice(0, 30)}, ${c.year}.`;
}

function refreshGroups(card) {
  const c = S.data.splits.find(x => x.key === card.dataset.key);
  const groups = {};
  card.querySelectorAll('.cand').forEach(el => {
    const g = el.querySelector('[data-grp]').value;
    el.className = `cand grp-${g}`;
    (groups[g] = groups[g] || []).push(c.candidacies[+el.dataset.i]);
  });
  const box = card.querySelector('.labels');
  const old = {};
  box.querySelectorAll('input').forEach(i => { old[i.dataset.label] = i.value; });
  box.innerHTML = Object.keys(groups).filter(g => g !== '1').map(g => `<div class="col-md-6"><div class="input-group input-group-sm">
      <span class="input-group-text grp-${g}">oznaka osobe ${g}</span>
      <input class="form-control" data-label="${g}" value="${esc(old[g] ?? suggestLabel(groups[g]))}"></div></div>`).join('');
  return groups;
}

function render() {
  tabs();
  const list = document.getElementById('list');
  const cases = S.tab === 'merge' ? S.data.merges : S.data.splits.filter(c => c.section === S.tab);
  // Open cases first; decided ones stay below, to undo.
  const kind = S.tab === 'merge' ? 'merges' : 'splits';
  const sorted = cases.filter(c => !S.decided[kind][c.key]).concat(cases.filter(c => S.decided[kind][c.key]));
  list.innerHTML = sorted.slice(0, S.shown).map(S.tab === 'merge' ? mergeCard : splitCard).join('')
    || '<p class="text-muted">Ništa za pregled.</p>';
  document.getElementById('more').innerHTML = sorted.length > S.shown
    ? `<button class="btn btn-outline-secondary btn-sm">Prikaži još (${sorted.length - S.shown})</button>` : '';
}

document.getElementById('tabs').addEventListener('click', e => {
  const a = e.target.closest('[data-tab]');
  if (!a) return;
  e.preventDefault();
  S.tab = a.dataset.tab; S.shown = 40;
  render();
  window.scrollTo(0, 0);
});
document.getElementById('more').addEventListener('click', e => { if (e.target.closest('button')) { S.shown += 40; render(); } });
document.getElementById('list').addEventListener('change', e => {
  if (e.target.matches('[data-grp]')) refreshGroups(e.target.closest('.case'));
});
document.getElementById('list').addEventListener('click', async e => {
  const card = e.target.closest('.case');
  if (!card) return;
  const { kind, key } = card.dataset;
  if (e.target.closest('[data-undo]')) {
    e.preventDefault();
    if (await decide(kind, key, { decision: null })) { card.outerHTML = (kind === 'merges' ? mergeCard : splitCard)((kind === 'merges' ? S.data.merges : S.data.splits).find(c => c.key === key)); tabs(); }
    return;
  }
  const b = e.target.closest('[data-decide]');
  if (!b) return;
  const body = { decision: b.dataset.decide, note: card.querySelector('[data-note]').value };
  if (kind === 'splits') body.name = S.data.splits.find(c => c.key === key).name;
  if (kind === 'splits' && body.decision === 'split') {
    const groups = refreshGroups(card);
    const labels = {};
    card.querySelectorAll('[data-label]').forEach(i => { labels[i.dataset.label] = i.value.trim(); });
    body.groups = Object.keys(groups).filter(g => g !== '1').map(g => ({
      label: labels[g],
      // Selector: the race (type, year, district) and the list's name, so
      // both rounds of a race go together.
      selectors: [...new Map(groups[g].map(c => [`${c.slug}|${c.year}|${c.district}|${c.prefix}`, [c.slug, c.year, c.district, c.prefix]])).values()],
    }));
    if (!body.groups.length) { alert('Svi nastupi su kod osobe 1: označi koji pripadaju drugoj osobi.'); return; }
    if (body.groups.some(g => !g.label)) { alert('Upiši oznaku za svaku osobu.'); return; }
  }
  if (await decide(kind, key, body)) {
    card.outerHTML = (kind === 'merges' ? mergeCard : splitCard)((kind === 'merges' ? S.data.merges : S.data.splits).find(c => c.key === key));
    tabs();
  }
});
load();
</script></body></html>
'''
