// Promjena izlaznosti (Analitika): where turnout changed most between two
// elections, per town or polling station, and which towns' turnout moves most
// (/api/analytics/turnout-change, /api/analytics/turnout-volatility; webapp/turnout_change.py).
// Part of the site script; the files share one global scope.

const TC_KIND = { sabor: 'Sabor', predsjednicki: 'Predsjednički', eu: 'Europski parlament', vijece: 'Lokalna vijeća' };
const TC_ROWS = 40;
// pending: the comparison asked for before the page loaded (openTurnoutChangeAt).
const _tc = { ready: false, elections: [], data: null, level: 'muni', measure: 'change', seq: 0, vol: null, volSort: 'spread', pending: null };

// Promjena izlaznosti on two elections of a kind (round 1), filtered to a
// county: the town page's "Izlaznost prema prethodnim izborima" rows.
function openTurnoutChangeAt(kind, year, baseYear, countyId) {
    _tc.pending = { kind, year, baseYear, county: countyId ? String(countyId) : '' };
    if (!activateModule('analytics-turnout-change', { pushState: true, focusInput: false })) return;
    if (_tc.elections.length) applyTcPending();
}

// Puts the pending comparison into the pickers; true when it did.
function applyTcPending() {
    const p = _tc.pending;
    if (!p) return false;
    const at = y => _tc.elections.findIndex(e => e.kind === p.kind && e.year === y && e.round === 1);
    const i = at(p.year), j = at(p.baseYear);
    if (i < 0 || j < 0) { _tc.pending = null; return false; }
    document.getElementById('tcNew').value = i;
    document.getElementById('tcBase').value = j;
    loadTurnoutChange();
    return true;
}

const tcNum = (v, d = 1) => (v == null ? '–' : v.toLocaleString('hr-HR', { minimumFractionDigits: d, maximumFractionDigits: d }));
// Turnout in per cent, a change in percentage points (as the map writes them).
const tcPct = v => (v == null ? '–' : `${tcNum(v)} %`);
const tcPP = v => (v == null ? '–' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${tcNum(Math.abs(v))} p.b.`);
const tcLabel = e => `${TC_KIND[e.kind]} ${e.year}.${e.round > 1 ? ' (2. krug)' : ''}`;

async function initTurnoutChange() {
    if (_tc.ready) return;
    _tc.ready = true;
    const kinds = await fetch('/api/map/elections').then(r => r.json());
    _tc.elections = kinds.flatMap(k => k.years.flatMap(y => y.rounds.map(r => ({ kind: k.kind, year: y.year, round: r }))))
        .sort((a, b) => b.year - a.year || Object.keys(TC_KIND).indexOf(a.kind) - Object.keys(TC_KIND).indexOf(b.kind) || a.round - b.round);
    const opts = _tc.elections.map((e, i) => `<option value="${i}">${tcLabel(e)}</option>`).join('');
    const selNew = document.getElementById('tcNew'), selBase = document.getElementById('tcBase');
    selNew.innerHTML = opts;
    selBase.innerHTML = opts;
    // The latest Sabor against the one before it.
    const sabor = _tc.elections.map((e, i) => [e, i]).filter(([e]) => e.kind === 'sabor' && e.round === 1);
    selNew.value = sabor[0][1];
    selBase.value = sabor[1][1];
    const reload = () => loadTurnoutChange();
    selNew.addEventListener('change', reload);
    selBase.addEventListener('change', reload);
    document.getElementById('tcSwap').addEventListener('click', () => {
        [selNew.value, selBase.value] = [selBase.value, selNew.value];
        reload();
    });
    document.getElementById('tcLevel').addEventListener('click', e => {
        const b = e.target.closest('[data-tc-level]');
        if (!b) return;
        _tc.level = b.dataset.tcLevel;
        document.querySelectorAll('#tcLevel button').forEach(x => x.classList.toggle('active', x === b));
        // A station of a few dozen voters swings by chance: start at 100.
        const min = document.getElementById('tcMin');
        if (_tc.level === 'station' && +min.value < 100) min.value = 100;
        if (_tc.level === 'muni' && +min.value === 100) min.value = 0;
        reload();
    });
    document.getElementById('tcMeasure').addEventListener('click', e => {
        const b = e.target.closest('[data-tc-measure]');
        if (!b) return;
        _tc.measure = b.dataset.tcMeasure;
        document.querySelectorAll('#tcMeasure button').forEach(x => x.classList.toggle('active', x === b));
        renderTurnoutChange();
    });
    document.getElementById('tcCounty').addEventListener('change', () => { renderTurnoutChange(); renderVolatility(); });
    document.getElementById('tcMerge').addEventListener('change', reload);
    document.getElementById('tcMin').addEventListener('input', renderTurnoutChange);
    document.getElementById('module-analytics-turnout-change').addEventListener('click', e => {
        const a = e.target.closest('[data-tc-place]');
        if (!a) return;
        e.preventDefault();
        if (a.dataset.tcStation) openStationAt(+a.dataset.tcCounty, +a.dataset.tcPlace, +a.dataset.tcStation);
        else if (activateModule('place', { pushState: false, focusInput: false })) openPlace(+a.dataset.tcPlace, { push: true });
    });
    const kindSel = document.getElementById('tvKind');
    kindSel.innerHTML = kinds.map(k => `<option value="${k.kind}">${TC_KIND[k.kind]}</option>`).join('');
    // Presidential first: one ballot for everyone, and a run since 2000.
    kindSel.value = 'predsjednicki';
    kindSel.addEventListener('change', loadVolatility);
    document.getElementById('tvSort').addEventListener('click', e => {
        const b = e.target.closest('[data-tv-sort]');
        if (!b) return;
        _tc.volSort = b.dataset.tvSort;
        document.querySelectorAll('#tvSort button').forEach(x => x.classList.toggle('active', x === b));
        renderVolatility();
    });
    renderTcMethod();
    if (!applyTcPending()) await loadTurnoutChange();
    loadVolatility();
}

async function loadTurnoutChange() {
    const n = _tc.elections[+document.getElementById('tcNew').value];
    const b = _tc.elections[+document.getElementById('tcBase').value];
    const seq = ++_tc.seq;
    const spinner = document.getElementById('tcSpinner');
    spinner.classList.add('show');
    const q = new URLSearchParams({ kind: n.kind, year: n.year, round: n.round, base_kind: b.kind, base_year: b.year, base_round: b.round, level: _tc.level });
    if (document.getElementById('tcMerge').checked) q.set('merge', '1');
    let d;
    try {
        d = await fetch(`/api/analytics/turnout-change?${q}`).then(r => r.json());
    } finally {
        if (seq === _tc.seq) spinner.classList.remove('show');
    }
    if (seq !== _tc.seq) return;
    _tc.data = d;
    document.getElementById('tcArea').style.display = '';
    // Counties: keep the one picked if the new data has it.
    const sel = document.getElementById('tcCounty');
    const keep = sel.value;
    const names = { ...(d.counties || {}), ...((_tc.vol && _tc.vol.counties) || {}) };
    sel.innerHTML = '<option value="">Cijela Hrvatska</option>' + Object.entries(names)
        .sort((x, y) => x[1].localeCompare(y[1], 'hr'))
        .map(([id, name]) => `<option value="${id}">${escapeHtml(docPartyCase(name))}</option>`).join('');
    if (names[keep]) sel.value = keep;
    // A comparison asked for from a town page: its county.
    if (_tc.pending) {
        if (names[_tc.pending.county]) sel.value = _tc.pending.county;
        _tc.pending = null;
    }
    renderTurnoutChange();
}

function tcRows() {
    const county = document.getElementById('tcCounty').value;
    const min = +document.getElementById('tcMin').value || 0;
    return (_tc.data.rows || []).filter(r => (!county || String(r.county_id) === county) && Math.min(r.reg, r.base_reg) >= min);   // in both elections
}

function renderTurnoutChange() {
    const d = _tc.data;
    if (!d || d.error) {
        document.getElementById('tcTiles').innerHTML = `<div class="col-12 text-muted">${escapeHtml((d && d.error) || '')}</div>`;
        return;
    }
    const key = _tc.measure;
    const rows = tcRows().slice().sort((a, b) => b[key] - a[key]);
    const nat = d.national;
    const up = rows.filter(r => r[key] > 0), down = rows.filter(r => r[key] < 0);
    const top = rows[0], bottom = rows[rows.length - 1];
    const where = r => (_tc.level === 'station' ? `${escapeHtml(docNameCase(r.muni))}, ${escapeHtml(r.name)}` : escapeHtml(docNameCase(r.name)));
    const tile = (title, big, sub) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    const unit = _tc.level === 'station' ? 'biračkih mjesta' : 'mjesta';
    document.getElementById('tcTiles').innerHTML =
        tile('Hrvatska', `${tcPct(nat.base)} → ${tcPct(nat.value)}`, `${tcPP(nat.change)}, ${nat.places.toLocaleString('hr-HR')} ${unit} na oba glasanja`)
        + tile(key === 'rel' ? 'Bolje od države' : 'Izlaznost porasla', up.length.toLocaleString('hr-HR'), `od ${rows.length.toLocaleString('hr-HR')} ${unit}; ${key === 'rel' ? 'lošije' : 'pala'} u ${down.length.toLocaleString('hr-HR')}`)
        + tile('Najveći rast', top ? `${tcPP(top[key])}` : '–', top ? where(top) : '')
        + tile('Najveći pad', bottom ? `${tcPP(bottom[key])}` : '–', bottom ? where(bottom) : '');
    const row = r => {
        const regChange = r.base_reg ? (r.reg - r.base_reg) / r.base_reg : 0;
        const flag = Math.abs(regChange) >= 0.25
            ? ` <i class="bi bi-exclamation-triangle-fill text-warning" title="Broj birača promijenio se za ${tcNum(regChange * 100, 0)} %: vjerojatno sređen popis birača ili promijenjeno područje biračkog mjesta"></i>` : '';
        const place = _tc.level === 'station'
            ? `<span class="tc-place" data-tc-place="${r.muni_id}" data-tc-county="${r.county_id}" data-tc-station="${r.id}" title="Otvori biračko mjesto">${escapeHtml(r.name)}</span><span class="tc-sub">${escapeHtml(docNameCase(r.muni))}</span>`
            : `<span class="tc-place" data-tc-place="${r.id}" title="Otvori stranicu mjesta">${escapeHtml(docNameCase(r.name))}</span><span class="tc-sub">${escapeHtml(docPartyCase(d.counties[r.county_id] || ''))}</span>`;
        // Over 100 %: minority-ballot voters who are not on this place's roll (Sabor 2020, 2024).
        const over = (r.value > 100 || r.base > 100)
            ? ` <i class="bi bi-exclamation-triangle-fill text-warning" title="Izlaznost iznad 100 %: dio birača koji su glasovali na manjinskom listiću nije upisan u popis birača ovog mjesta (Sabor 2020. i 2024.; DIP za njih ne objavljuje broj upisanih)."></i>` : '';
        return `<tr><td>${place}<span class="tc-parties">${tcPartyCell(r)}</span></td><td class="text-end text-nowrap">${tcPct(r.base)}</td><td class="text-end text-nowrap">${tcPct(r.value)}${over}</td>
            <td class="text-end text-nowrap fw-semibold ${r.change > 0 ? 'text-success' : r.change < 0 ? 'text-danger' : ''}">${tcPP(r.change)}</td>
            <td class="text-end text-nowrap ${r.rel > 0 ? 'text-success' : r.rel < 0 ? 'text-danger' : ''}">${tcPP(r.rel)}</td>
            <td class="text-end text-nowrap">${r.base_reg.toLocaleString('hr-HR')} → ${r.reg.toLocaleString('hr-HR')}${flag}</td></tr>`;
    };
    const none = '<tr><td colspan="6" class="text-muted">Nijedno.</td></tr>';
    const ups = up.slice(0, TC_ROWS), downs = down.slice().reverse().slice(0, TC_ROWS);
    document.getElementById('tcUp').innerHTML = ups.map(row).join('') || none;
    document.getElementById('tcDown').innerHTML = downs.map(row).join('') || none;
    renderTcParties(rows, ups, downs);
}

const tcVotes = v => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toLocaleString('hr-HR')}`;
const tcPartyColor = label => MAP_PARTY_COLORS[(label || '').toUpperCase()] || '#adb5bd';

// A place's biggest vote gain and loss among the parties carried.
function tcPartyCell(r) {
    const ps = _tc.data.parties || [];
    if (!ps.length || !r.pv) return '';
    const dv = r.pv.map((v, i) => v - r.pb[i]);
    const hi = dv.indexOf(Math.max(...dv)), lo = dv.indexOf(Math.min(...dv));
    const line = (i, up) => `<span class="text-nowrap me-2" title="${up ? 'Najviše dobila' : 'Najviše izgubila'} glasova: ${escapeHtml(ps[i].label)}">`
        + `<i class="bi bi-caret-${up ? 'up' : 'down'}-fill ${up ? 'text-success' : 'text-danger'}"></i>${escapeHtml(ps[i].label.length > 14 ? ps[i].label.slice(0, 13) + '…' : ps[i].label)} ${tcVotes(dv[i])}</span>`;
    return `${dv[hi] > 0 ? line(hi, true) : ''}${dv[lo] < 0 ? line(lo, false) : ''}`;
}

// The parties' vote change over a set of places, in votes and in points of
// those places' list votes.
function tcPartySums(rows) {
    const ps = _tc.data.parties || [];
    const tv = rows.reduce((a, r) => a + r.tv, 0), tb = rows.reduce((a, r) => a + r.tb, 0);
    return ps.map((p, i) => {
        const v = rows.reduce((a, r) => a + r.pv[i], 0), b = rows.reduce((a, r) => a + r.pb[i], 0);
        return { dv: v - b, ds: tv && tb ? (v / tv - b / tb) * 100 : null };
    });
}

function renderTcParties(rows, ups, downs) {
    const ps = _tc.data.parties || [];
    const n = _tc.data.election, b = _tc.data.base;
    const unit = _tc.level === 'station' ? 'biračkih mjesta' : 'mjesta';
    document.getElementById('tcPartiesUpHead').textContent = `${ups.length} ${unit} s najvećim rastom`;
    document.getElementById('tcPartiesDownHead').textContent = `${downs.length} ${unit} s najvećim padom`;
    document.getElementById('tcPartiesSub').textContent = `Promjena broja glasova stranaka od ${tcLabel(b)} do ${tcLabel(n)}, u postotnim bodovima njihova udjela u glasovima tih mjesta. `
        + (_tc.data.merge
            ? 'Preimenovana stranka računa se kao jedna (ista registracija u registru stranaka ili njezin nasljednik).'
            : 'Stranka je ista ako je ista na karti općina: preimenovana stranka vodi se odvojeno (prekidač „spoji preimenovane stranke” spaja ih).');
    const all = tcPartySums(rows), su = tcPartySums(ups), sd = tcPartySums(downs);
    const cell = x => `<td class="text-end text-nowrap"><span class="${x.dv > 0 ? 'text-success' : x.dv < 0 ? 'text-danger' : ''}">${tcVotes(x.dv)}</span>`
        + (x.ds == null ? '' : `<span class="tc-sub">${tcPP(Math.round(x.ds * 10) / 10)}</span>`) + '</td>';
    document.getElementById('tcParties').innerHTML = ps.map((p, i) => {
        const only = p.in[0] && !p.in[1] ? ` <span class="text-muted">(samo ${b.year}.)</span>` : !p.in[0] && p.in[1] ? ` <span class="text-muted">(samo ${n.year}.)</span>` : '';
        return `<tr><td class="text-nowrap"><span class="sw-dot" style="background:${tcPartyColor(p.label)}"></span>${escapeHtml(p.label)}${only}</td>${cell(all[i])}${cell(su[i])}${cell(sd[i])}</tr>`;
    }).join('') || '<tr><td colspan="4" class="text-muted">Nema stranaka na tim izborima.</td></tr>';
}

async function loadVolatility() {
    const kind = document.getElementById('tvKind').value;
    document.getElementById('tvRows').innerHTML = '<tr><td colspan="5" class="text-muted"><span class="spinner-border spinner-border-sm me-2"></span>Učitavam…</td></tr>';
    const d = await fetch(`/api/analytics/turnout-volatility?kind=${kind}`).then(r => r.json());
    if (document.getElementById('tvKind').value !== kind) return;
    _tc.vol = d;
    renderVolatility();
}

// Turnout against the country's, election by election, as a small line with the country at zero.
function tcSpark(r, years) {
    const w = 120, h = 28, pad = 3, lim = 30;
    const pts = years.map((y, i) => (r.rel[y] == null ? null : [pad + i * (w - 2 * pad) / Math.max(1, years.length - 1),
        h / 2 - Math.max(-lim, Math.min(lim, r.rel[y])) / lim * (h / 2 - pad)]));
    const line = pts.filter(Boolean).map(p => p.map(v => v.toFixed(1)).join(',')).join(' ');
    const tip = years.filter(y => r.rel[y] != null).map(y => `${y}.: ${tcPP(r.rel[y])}`).join(', ');
    return `<svg class="tc-spark" width="${w}" height="${h}" role="img" aria-label="${escapeHtml(tip)}"><title>${escapeHtml(tip)}</title>`
        + `<line x1="0" x2="${w}" y1="${h / 2}" y2="${h / 2}"></line><polyline points="${line}"></polyline>`
        + pts.filter(Boolean).map(p => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="1.6"></circle>`).join('') + '</svg>';
}

function renderVolatility() {
    const d = _tc.vol;
    if (!d) return;
    const county = document.getElementById('tcCounty').value;
    let rows = d.rows.filter(r => !county || String(r.county_id) === county);
    // Above / below: those never on the other side of the country, by their mean.
    if (_tc.volSort === 'spread') rows = rows.slice().sort((a, b) => b.spread - a.spread);
    else if (_tc.volSort === 'above') rows = rows.filter(r => Object.values(r.rel).every(v => v > 0)).sort((a, b) => b.mean - a.mean);
    else rows = rows.filter(r => Object.values(r.rel).every(v => v < 0)).sort((a, b) => a.mean - b.mean);
    const years = d.years;
    document.getElementById('tvSub').textContent = `${d.label}, ${years[0]}.–${years[years.length - 1]}. (${years.length} izbora, prvi krug): izlaznost mjesta minus izlaznost u cijeloj zemlji na istim izborima. `
        + (_tc.volSort === 'spread' ? 'Najviše skače: najveće odstupanje te razlike od izbora do izbora.'
            : _tc.volSort === 'above' ? `Na svim izborima iznad države: ${rows.length} mjesta.` : `Na svim izborima ispod države: ${rows.length} mjesta.`);
    document.getElementById('tvRows').innerHTML = rows.slice(0, TC_ROWS).map(r => `<tr>
        <td><span class="tc-place" data-tc-place="${r.id}" title="Otvori stranicu mjesta">${escapeHtml(docNameCase(r.name))}</span><span class="tc-sub">${escapeHtml(docPartyCase(d.counties[r.county_id] || ''))}</span></td>
        <td class="text-end text-nowrap ${r.mean > 0 ? 'text-success' : 'text-danger'}">${tcPP(r.mean)}</td>
        <td class="text-end text-nowrap">${tcNum(r.spread)} p.b.</td><td class="text-end text-nowrap">${tcNum(r.span)} p.b.</td>
        <td>${tcSpark(r, years)}</td></tr>`).join('') || '<tr><td colspan="5" class="text-muted">Nijedno.</td></tr>';
}

function renderTcMethod() {
    document.getElementById('tcMethod').innerHTML =
        '<b>Kako se čita.</b> Izlaznost (%) je udio birača koji su glasovali od upisanih, kao na karti općina: biračka mjesta grada ili općine zbrojena, glasovanje u inozemstvu nije uključeno, a zagrebačke izborne jedinice za Sabor računaju se kao Grad Zagreb. '
        + 'Promjena je u postotnim bodovima (p.b.); <b>prema državi</b> je promjena mjesta minus promjena u svim mjestima koja se uspoređuju. Biračko mjesto je isto ako je na istom mjestu (zgradi): preimenovano biračko mjesto se uspoređuje, premješteno ne. '
        + 'Lokalni izbori: gradska i općinska vijeća. Za Sabor (2003.–2024.) izlaznost mjesta uključuje i birače koji su glasovali na listiću za manjinske zastupnike (XII. izborna jedinica), koje službena izlaznost DIP-a ne broji, pa se izlaznost Hrvatske ovdje razlikuje od službene. '
        + 'Glasovi stranaka: glasovi lista koje stranka vodi (koalicija pod prvom navedenom strankom, kao na karti); kandidat na predsjedničkim izborima vodi se kao svoja „stranka”.';
}
