// Promjena izlaznosti (Analitika): what changed between two elections, town by
// town, as three maps answering three questions - where turnout changed, who
// gained and lost the votes, and where another party came first - plus which
// towns' turnout moves most over every election
// (/api/analytics/turnout-change, /api/analytics/turnout-volatility; webapp/turnout_change.py).
// Part of the site script; the files share one global scope.

const TC_KIND = { sabor: 'Sabor', predsjednicki: 'Predsjednički', eu: 'Europski parlament', vijece: 'Lokalna vijeća' };
const TC_ROWS = 40;
const TC_LIST = 10;          // places per list beside a map
const TC_OTHERS = '__others';  // every list outside the largest parties
// pending: the comparison asked for before the page loaded (openTurnoutChangeAt).
const _tc = { ready: false, elections: [], data: null, seq: 0, vol: null, volSort: 'spread', pending: null, colors: {}, mapsReady: false };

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
    document.getElementById('tcCounty').addEventListener('change', () => { renderTurnoutChange(); renderVolatility(); });
    document.getElementById('module-analytics-turnout-change').addEventListener('click', e => {
        const a = e.target.closest('[data-tc-place]');
        if (!a) return;
        e.preventDefault();
        tcOpenPlace(+a.dataset.tcPlace);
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
    // Najpromjenjivija mjesta is folded away; load it when opened.
    document.getElementById('tvCard').addEventListener('toggle', e => { if (e.target.open && !_tc.vol) loadVolatility(); });
    renderTcMethod();
    tcBuildMaps();
    if (!applyTcPending()) await loadTurnoutChange();
}

// A place opens Prema lokaciji on the two elections compared.
function tcOpenPlace(id) {
    const r = _tc.byId && _tc.byId[id];
    if (!r || !_tc.data) return;
    const n = _tc.data.election, b = _tc.data.base;
    openLocationOnly(r.county_id, r.id, [b, n], `${tcLabel(b)} i ${tcLabel(n)}`);
}

async function loadTurnoutChange() {
    const n = _tc.elections[+document.getElementById('tcNew').value];
    const b = _tc.elections[+document.getElementById('tcBase').value];
    const seq = ++_tc.seq;
    const spinner = document.getElementById('tcSpinner');
    spinner.classList.add('show');
    const q = new URLSearchParams({ kind: n.kind, year: n.year, round: n.round, base_kind: b.kind, base_year: b.year, base_round: b.round, level: 'muni' });
    let d;
    try {
        d = await fetch(`/api/analytics/turnout-change?${q}`).then(r => r.json());
    } finally {
        if (seq === _tc.seq) spinner.classList.remove('show');
    }
    if (seq !== _tc.seq) return;
    _tc.data = d;
    tcAssignColors(d);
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
    return (_tc.data.rows || []).filter(r => !county || String(r.county_id) === county);
}

// --- Party names and colours ---

function tcAssignColors(d) {
    // The map's colours for the main parties, the map's palette for the rest,
    // in order of size, so a party keeps its colour across the three maps.
    _tc.colors = {};
    let next = 0;
    const keys = [...(d.parties || []).map(p => p.key), ...Object.keys(d.labels || {})];
    keys.forEach(k => {
        if (!_tc.colors[k]) _tc.colors[k] = partyColor(k, d.election && d.election.year) || partyColor(tcName(k), d.election && d.election.year) || MAP_PALETTE[next++ % MAP_PALETTE.length];
    });
    _tc.colors[TC_OTHERS] = '#adb5bd';
}
const tcName = k => (k === TC_OTHERS ? 'Ostale liste'
    : ((_tc.data.labels || {})[k] || ((_tc.data.parties || []).find(p => p.key === k) || {}).label || k));
const tcColor = k => _tc.colors[k] || '#adb5bd';
const tcDot = k => `<span class="sw-dot" style="background:${tcColor(k)}"></span>`;
const tcVotes = v => `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toLocaleString('hr-HR')}`;
const tcShare = (n, t) => (t ? n / t * 100 : 0);
const tcPlaceLink = r => `<span class="tc-place" data-tc-place="${r.id}" title="Rezultati mjesta na ova dva izbora (Prema lokaciji)">${escapeHtml(docNameCase(r.name))}</span>`;

// --- The three maps: the outlines once, drawn three times with <use> ---

async function tcBuildMaps() {
    let shapes;
    try {
        shapes = await fetch('/static/hr_municipalities.json').then(r => r.json());
    } catch (e) {
        ['tcMapTurnout', 'tcMapGain', 'tcMapFlip'].forEach(id => {
            document.getElementById(id).innerHTML = '<div class="text-muted small">Karta trenutačno nije dostupna.</div>';
        });
        return;
    }
    // One hidden copy of every outline; each map refers to them.
    document.getElementById('module-analytics-turnout-change').insertAdjacentHTML('beforeend',
        `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>${
            shapes.shapes.map((s, i) => `<path id="tcs-${i}" d="${s.d}"></path>`).join('')}</defs></svg>`);
    const uses = shapes.shapes.map((s, i) => `<use href="#tcs-${i}" data-id="${s.id ?? ''}" data-name="${escapeHtml(s.name)}"></use>`).join('');
    [['tcMapTurnout', 'tcTipTurnout', tcTipTurnout, 'promjena izlaznosti'],
     ['tcMapGain', 'tcTipGain', tcTipGain, 'stranka koja je dobila najviše glasova'],
     ['tcMapFlip', 'tcTipFlip', tcTipFlip, 'mjesta u kojima je pobijedila druga stranka']].forEach(([id, tipId, tipHtml, what]) => {
        const holder = document.getElementById(id);
        holder.innerHTML = `<svg viewBox="${shapes.viewBox}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Karta općina i gradova: ${what}">${uses}</svg>`;
        const svg = holder.querySelector('svg'), tip = document.getElementById(tipId), wrap = holder.parentElement;
        svg.addEventListener('mousemove', e => {
            const u = e.target.closest('use');
            if (!u || !_tc.data) { tip.style.display = 'none'; return; }
            const r = _tc.byId && _tc.byId[u.dataset.id];
            tip.innerHTML = `<b>${escapeHtml(docNameCase(u.dataset.name))}</b>` + (r ? tipHtml(r) : '<br>Nema rezultata na oba glasanja.')
                + (r ? `<div class="text-muted mt-1" style="font-size:.72rem;">${tapWord()} rezultate mjesta na ova dva izbora</div>` : '');
            const box = wrap.getBoundingClientRect();
            tip.style.display = 'block';
            let x = e.clientX - box.left + 14;
            if (x + tip.offsetWidth > box.width) x = e.clientX - box.left - tip.offsetWidth - 14;
            tip.style.left = `${Math.max(0, x)}px`;
            tip.style.top = `${e.clientY - box.top + 14}px`;
        });
        svg.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
        touchPreview(svg, t => (t.closest && t.closest('use') ? t.closest('use').dataset.id : null), null,
            () => { tip.style.display = 'none'; });
        svg.addEventListener('click', e => {
            const u = e.target.closest('use');
            if (u && _tc.byId && _tc.byId[u.dataset.id]) tcOpenPlace(+u.dataset.id);
        });
    });
    _tc.mapsReady = true;
    if (_tc.data) renderTcMaps();
}

// Colours each map's places by fill(row); a place outside the county picked stays faint.
function tcPaint(id, fill) {
    const county = document.getElementById('tcCounty').value;
    document.querySelectorAll(`#${id} use`).forEach(u => {
        const r = _tc.byId[u.dataset.id];
        u.style.fill = r ? fill(r) : MAP_NO_DATA;
        u.classList.toggle('dim', !!county && !(r && String(r.county_id) === county));
    });
}

// --- Rendering ---

function renderTurnoutChange() {
    const d = _tc.data;
    if (!d || d.error) {
        document.getElementById('tcTiles').innerHTML = `<div class="col-12 text-muted">${escapeHtml((d && d.error) || '')}</div>`;
        return;
    }
    _tc.byId = Object.fromEntries((d.rows || []).map(r => [r.id, r]));
    const rows = tcRows();
    const up = rows.filter(r => r.change > 0), down = rows.filter(r => r.change < 0);
    const flips = rows.filter(r => r.flip);
    const sums = tcPartyChanges(rows);
    const gain = sums.filter(x => x.key !== TC_OTHERS).sort((a, b) => b.dv - a.dv)[0];
    // Turnout over the places shown (the county, or the country).
    const reg = f => rows.reduce((a, r) => a + r[f], 0);
    const cast = (pct, f) => rows.reduce((a, r) => a + (r[pct] || 0) / 100 * r[f], 0);
    const before = reg('base_reg') ? cast('base', 'base_reg') / reg('base_reg') * 100 : null;
    const after = reg('reg') ? cast('value', 'reg') / reg('reg') * 100 : null;
    const county = document.getElementById('tcCounty');
    const where = county.value ? docPartyCase(county.selectedOptions[0].text) : 'Hrvatska';
    const tile = (title, big, sub) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    document.getElementById('tcTiles').innerHTML =
        tile(`Izlaznost, ${escapeHtml(where)}`, `${tcPct(before)} → ${tcPct(after)}`,
            before != null && after != null ? tcPP(Math.round((after - before) * 10) / 10) : '')
        + tile('Izlaznost porasla', `${up.length.toLocaleString('hr-HR')}`, `od ${rows.length.toLocaleString('hr-HR')} mjesta; pala u ${down.length.toLocaleString('hr-HR')}`)
        + tile('Najviše novih glasova', gain && gain.dv > 0 ? `${tcDot(gain.key)}${escapeHtml(tcName(gain.key))}` : '–',
            gain && gain.dv > 0 ? `${tcVotes(gain.dv)} glasova` : '')
        + tile('Pobijedio netko drugi', `${flips.length.toLocaleString('hr-HR')}`, `od ${rows.length.toLocaleString('hr-HR')} mjesta`);
    renderTcTurnout(rows, up, down);
    renderTcParties(rows, sums);
    renderTcFlips(rows, flips);
    renderTcMaps();
}

function renderTcMaps() {
    if (!_tc.mapsReady || !_tc.data || !_tc.byId) return;
    const rows = tcRows();
    const L = mapSwingLimit(rows.map(r => r.change));
    _tc.limit = L;
    tcPaint('tcMapTurnout', r => mapSwingColor(r.change / L));
    tcPaint('tcMapGain', r => { const g = tcGainer(r); return g ? tcColor(g.key) : MAP_NO_DATA; });
    tcPaint('tcMapFlip', r => (r.flip ? tcColor(r.flip.to) : TC_SAME));
}
const TC_SAME = '#e3e7ec';

// 1. Turnout
function renderTcTurnout(rows, up, down) {
    const d = _tc.data;
    document.getElementById('tcTurnoutSub').textContent = `Izlaznost u svakom gradu i općini, ${tcLabel(d.base)} → ${tcLabel(d.election)} Zeleno je rast, smeđe pad; što tamnije, to veća promjena.`;
    const L = mapSwingLimit(rows.map(r => r.change));
    document.getElementById('tcLegendTurnout').innerHTML = `
        <div class="map-gradient" style="background:linear-gradient(90deg, ${mapSwingColor(-1)}, ${mapSwingColor(0)}, ${mapSwingColor(1)})"></div>
        <div class="d-flex justify-content-between text-muted" style="font-size:.75rem;"><span>pad ${tcPP(-L)} ili više</span><span>bez promjene</span><span>rast ${tcPP(L)} ili više</span></div>`;
    const item = r => {
        const regChange = r.base_reg ? (r.reg - r.base_reg) / r.base_reg : 0;
        const flag = Math.abs(regChange) >= 0.25
            ? ` <i class="bi bi-exclamation-triangle-fill text-warning" title="Broj birača promijenio se za ${tcNum(regChange * 100, 0)} % (${r.base_reg.toLocaleString('hr-HR')} → ${r.reg.toLocaleString('hr-HR')}): vjerojatno sređen popis birača, pa promjena izlaznosti nije samo promjena navika."></i>` : '';
        const over = (r.value > 100 || r.base > 100)
            ? ` <i class="bi bi-exclamation-triangle-fill text-warning" title="Izlaznost iznad 100 %: dio birača koji su glasovali na manjinskom listiću nije upisan u popis birača ovog mjesta (Sabor 2020. i 2024.)."></i>` : '';
        return `<div class="tc-li">${tcPlaceLink(r)}${flag}${over}<span class="tc-val text-muted">${tcPct(r.base)} → ${tcPct(r.value)}</span>
            <span class="tc-val fw-semibold ${r.change > 0 ? 'text-success' : 'text-danger'}">${tcPP(r.change)}</span></div>`;
    };
    const none = '<div class="text-muted small">Nijedno.</div>';
    document.getElementById('tcUp').innerHTML = up.slice().sort((a, b) => b.change - a.change).slice(0, TC_LIST).map(item).join('') || none;
    document.getElementById('tcDown').innerHTML = down.slice().sort((a, b) => a.change - b.change).slice(0, TC_LIST).map(item).join('') || none;
}

function tcTipTurnout(r) {
    return `<br>Izlaznost: ${tcPct(r.base)} → <b>${tcPct(r.value)}</b> (${tcPP(r.change)})`
        + `<br><span class="text-muted">Birača: ${r.base_reg.toLocaleString('hr-HR')} → ${r.reg.toLocaleString('hr-HR')}</span>`;
}

// 2. Votes: each party's change in votes (the largest parties, the rest as one).
function tcRowChanges(r) {
    const ps = _tc.data.parties || [];
    const out = ps.map((p, i) => ({ key: p.key, v: r.pv[i], b: r.pb[i] }));
    const restV = r.tv - r.pv.reduce((a, x) => a + x, 0), restB = r.tb - r.pb.reduce((a, x) => a + x, 0);
    out.push({ key: TC_OTHERS, v: restV, b: restB });
    return out;
}

// The party that gained most votes in a place; none where every party lost.
function tcGainer(r) {
    const best = tcRowChanges(r).map(x => ({ key: x.key, dv: x.v - x.b })).sort((a, b) => b.dv - a.dv)[0];
    return best && best.dv > 0 ? best : null;
}

function tcPartyChanges(rows) {
    const keys = [...(_tc.data.parties || []).map(p => p.key), TC_OTHERS];
    const acc = Object.fromEntries(keys.map(k => [k, { key: k, v: 0, b: 0 }]));
    rows.forEach(r => tcRowChanges(r).forEach(x => { acc[x.key].v += x.v; acc[x.key].b += x.b; }));
    const tv = rows.reduce((a, r) => a + r.tv, 0), tb = rows.reduce((a, r) => a + r.tb, 0);
    return keys.map(k => ({ ...acc[k], dv: acc[k].v - acc[k].b, ds: tcShare(acc[k].v, tv) - tcShare(acc[k].b, tb) }));
}

function renderTcParties(rows, sums) {
    const d = _tc.data, n = d.election, b = d.base;
    const ps = Object.fromEntries((d.parties || []).map(p => [p.key, p]));
    const tv = rows.reduce((a, r) => a + r.tv, 0), tb = rows.reduce((a, r) => a + r.tb, 0);
    document.getElementById('tcPartiesSub').textContent = `Koliko je glasova svaka stranka dobila ili izgubila od ${tcLabel(b)} do ${tcLabel(n)} u mjestima koja se uspoređuju. `
        + 'Ista stranka je ista kao na karti općina (Domovinski pokret Miroslava Škore je DP, Most nezavisnih lista Most, Hrvatska narodna stranka HNS); koalicija se vodi pod strankom koja je predvodi.';
    const shown = sums.filter(x => x.v || x.b).sort((a, b) => b.dv - a.dv);
    const best = shown.filter(x => x.key !== TC_OTHERS)[0], worst = shown.filter(x => x.key !== TC_OTHERS).slice(-1)[0];
    document.getElementById('tcPartySummary').innerHTML = `<div class="small">Glasova za liste: ${tb.toLocaleString('hr-HR')} → <b>${tv.toLocaleString('hr-HR')}</b> (${tcVotes(tv - tb)}).`
        + (best && best.dv > 0 ? ` Najviše je dobio ${tcDot(best.key)}<b>${escapeHtml(tcName(best.key))}</b> (${tcVotes(best.dv)})` : '')
        + (worst && worst.dv < 0 ? `, najviše izgubio ${tcDot(worst.key)}<b>${escapeHtml(tcName(worst.key))}</b> (${tcVotes(worst.dv)}).` : '.') + '</div>';
    const max = Math.max(1, ...shown.map(x => Math.abs(x.dv)));
    document.getElementById('tcParties').innerHTML = shown.map(x => {
        const p = ps[x.key];
        const only = p && p.in[0] && !p.in[1] ? ` (samo ${b.year}.)` : p && !p.in[0] && p.in[1] ? ` (samo ${n.year}.)` : '';
        const w = Math.abs(x.dv) / max * 100;
        return `<div class="tc-bar-row" title="${escapeHtml(tcName(x.key))}${only}: ${x.b.toLocaleString('hr-HR')} → ${x.v.toLocaleString('hr-HR')} glasova (udio ${tcPP(Math.round(x.ds * 10) / 10)})">
            <span class="lbl">${tcDot(x.key)}${escapeHtml(tcName(x.key))}<span class="text-muted small">${only}</span></span>
            <span class="neg">${x.dv < 0 ? `<i style="width:${w}%"></i>` : ''}</span>
            <span class="pos">${x.dv > 0 ? `<i style="width:${w}%"></i>` : ''}</span>
            <span class="val ${x.dv > 0 ? 'text-success' : x.dv < 0 ? 'text-danger' : ''}">${tcVotes(x.dv)}</span></div>`;
    }).join('') || '<div class="text-muted small">Nema stranaka na tim izborima.</div>';
    // The map's legend: in how many places each party gained most.
    const count = {};
    rows.forEach(r => { const g = tcGainer(r); const k = g ? g.key : ''; count[k] = (count[k] || 0) + 1; });
    document.getElementById('tcLegendGain').innerHTML = Object.entries(count).filter(([k]) => k)
        .sort((a, b) => b[1] - a[1])
        .map(([k, c]) => `<div class="map-legend-row"><i style="background:${tcColor(k)}"></i><span>${escapeHtml(tcName(k))}</span><span>${c} mjesta</span></div>`).join('')
        + (count[''] ? `<div class="map-legend-row"><i style="background:${MAP_NO_DATA}"></i><span class="text-muted">Sve stranke izgubile glasove</span><span>${count['']} mjesta</span></div>` : '');
}

function tcTipGain(r) {
    const ch = tcRowChanges(r).map(x => ({ ...x, dv: x.v - x.b })).filter(x => x.v || x.b).sort((a, b) => b.dv - a.dv);
    const line = x => `<br>${tcDot(x.key)}${escapeHtml(tcName(x.key))}: ${x.b.toLocaleString('hr-HR')} → ${x.v.toLocaleString('hr-HR')} (<b>${tcVotes(x.dv)}</b>)`;
    return ch.slice(0, 3).map(line).join('') + (ch.length > 4 ? '<br>…' : '') + (ch.length > 3 ? line(ch[ch.length - 1]) : '');
}

// 3. Another winner
const tcFlipText = (k, s) => `${tcDot(k)}${escapeHtml(tcName(k))} ${tcNum(s)} %`;

function renderTcFlips(rows, flips) {
    const d = _tc.data;
    document.getElementById('tcFlipSub').textContent = `Mjesta u kojima je ${tcLabel(d.election)} prva bila druga stranka (ili kandidat) nego ${tcLabel(d.base)}, u boji nove pobjednice; sivo je isti pobjednik.`;
    const pairs = {};
    flips.forEach(r => { const k = `${r.flip.from}|${r.flip.to}`; pairs[k] = (pairs[k] || 0) + 1; });
    const sorted = Object.entries(pairs).sort((a, b) => b[1] - a[1]);
    document.getElementById('tcFlipPairs').innerHTML = flips.length
        ? `<div class="fw-semibold small mb-1">Od koga je pobjeda prešla kome</div>` + sorted.slice(0, 8).map(([k, c]) => {
            const [f, t] = k.split('|');
            return `<div class="map-legend-row"><span class="tc-flip">${tcDot(f)}${escapeHtml(tcName(f))} <i class="bi bi-arrow-right"></i> ${tcDot(t)}${escapeHtml(tcName(t))}</span><span>${c} mjesta</span></div>`;
        }).join('') + (sorted.length > 8 ? `<div class="text-muted small">i još ${sorted.length - 8} parova</div>` : '')
        : '<div class="text-muted small">Svugdje je pobijedila ista stranka.</div>';
    document.getElementById('tcFlips').innerHTML = flips.slice().sort((a, b) => b.flip.swing - a.flip.swing).slice(0, 15).map(r => {
        const f = r.flip;
        return `<div class="tc-li flex-wrap">${tcPlaceLink(r)}
            <div class="w-100 small text-muted">${tcFlipText(f.from, f.before[0])} : ${tcFlipText(f.to, f.before[1])} <i class="bi bi-arrow-right"></i> ${tcFlipText(f.to, f.after[1])} : ${tcFlipText(f.from, f.after[0])}</div></div>`;
    }).join('') || '<div class="text-muted small">Nijedno.</div>';
    const winners = {};
    flips.forEach(r => { winners[r.flip.to] = (winners[r.flip.to] || 0) + 1; });
    document.getElementById('tcLegendFlip').innerHTML = Object.entries(winners).sort((a, b) => b[1] - a[1])
        .map(([k, c]) => `<div class="map-legend-row"><i style="background:${tcColor(k)}"></i><span>Nova pobjednica: ${escapeHtml(tcName(k))}</span><span>${c} mjesta</span></div>`).join('')
        + `<div class="map-legend-row"><i style="background:${TC_SAME}"></i><span class="text-muted">Isti pobjednik</span><span>${rows.length - flips.length} mjesta</span></div>`;
}

function tcTipFlip(r) {
    const first = (w, t) => (w && w[0] ? `${tcDot(w[0][0])}${escapeHtml(tcName(w[0][0]))} ${tcNum(tcShare(w[0][1], t))} %` : '–');
    const f = r.flip;
    return `<br>Prije: ${first(r.wb, r.tb)}<br>Poslije: ${first(r.w, r.tv)}`
        + (f ? '<br><b>Novi pobjednik</b>' : '<br><span class="text-muted">Isti pobjednik</span>');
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
        + 'Promjena je u postotnim bodovima (p.b.). Velika promjena broja birača (oznaka <i class="bi bi-exclamation-triangle-fill text-warning"></i>) obično znači sređen popis birača, a ne drukčije navike. '
        + 'Lokalni izbori: gradska i općinska vijeća. Za Sabor (2003.–2024.) izlaznost mjesta uključuje i birače koji su glasovali na listiću za manjinske zastupnike (XII. izborna jedinica), koje službena izlaznost DIP-a ne broji. '
        + 'Glasovi stranaka: glasovi lista koje stranka vodi (koalicija pod prvom navedenom strankom, kao na karti); kandidat na predsjedničkim izborima vodi se kao svoja „stranka”. Zato i promjena koalicije izgleda kao promjena pobjednika: IDS je 2020. bio na listi koju je predvodio SDP, a 2024. samostalno. '
        + '„Ostale liste” su sve liste izvan najvećih stranaka.';
}
