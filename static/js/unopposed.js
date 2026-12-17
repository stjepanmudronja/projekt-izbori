// Izbori bez protukandidata (Analitika): races with one candidate
// (/api/analytics/bez-protukandidata; webapp/unopposed.py).
// Part of the site script; the files share one global scope.

const UN_KIND_COLORS = { opcina: '#2f5d9e', grad: '#7aa6d8', zupanija: '#c9d8ee' };
const UN_KIND_SHORT = { opcina: 'Općina', grad: 'Grad', zupanija: 'Županija' };
const UN_TURNOUT_COLORS = { unopposed: '#d9822b', contested: '#5a6b7d' };
const UN_MAP_SCALE = ['#eef1f5', '#fde3c4', '#f8b46b', '#e9822f', '#c2561b', '#8a3510'];
const _un = { ready: false, data: null, kind: 'sve', listYear: null, mapYear: 'sve', charts: {}, muniReady: false };

const unPct = (a, b) => (b ? `${(a / b * 100).toLocaleString('hr-HR', { maximumFractionDigits: 1 })} %` : '–');
const unNum = v => (v == null ? '–' : v.toLocaleString('hr-HR'));
const unTurn = v => (v == null ? '–' : `${v.toLocaleString('hr-HR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`);
const unKindOn = k => _un.kind === 'sve' || _un.kind === k;
const unPlace = r => (r.place_id ? placeLinkHtml(r.place_id, docNameCase(r.place)) : escapeHtml(docNameCase(r.place)));
const unPerson = r => personLinkHtml(docNameCase(r.name), r.person_id);

async function initUnopposed() {
    if (_un.ready) return;
    _un.ready = true;
    const spinner = document.getElementById('unSpinner');
    spinner.classList.add('show');
    try {
        _un.data = await fetch('/api/analytics/bez-protukandidata').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    const d = _un.data;
    document.getElementById('unArea').style.display = '';
    _un.listYear = d.years[d.years.length - 1];
    document.getElementById('unKinds').innerHTML = [['sve', 'Sve'], ...d.kinds.map(k => [k.key, k.label])].map(([k, l]) =>
        `<button type="button" class="btn btn-sm btn-outline-primary${k === _un.kind ? ' active' : ''}" data-un-kind="${k}">${escapeHtml(l)}</button>`).join('');
    document.getElementById('unKinds').addEventListener('click', e => {
        const b = e.target.closest('[data-un-kind]');
        if (!b) return;
        _un.kind = b.dataset.unKind;
        document.querySelectorAll('#unKinds button').forEach(x => x.classList.toggle('active', x === b));
        renderUnopposed();
    });
    const yearOpts = sel => d.years.slice().reverse().map(y => `<option value="${y}"${y === sel ? ' selected' : ''}>${y}.</option>`).join('');
    document.getElementById('unListYear').innerHTML = '<option value="sve">Svi izbori</option>' + yearOpts(_un.listYear);
    document.getElementById('unListYear').addEventListener('change', e => { _un.listYear = e.target.value === 'sve' ? 'sve' : +e.target.value; renderUnList(); });
    document.getElementById('unListSearch').addEventListener('input', renderUnList);
    document.getElementById('unMapYear').innerHTML = '<option value="sve">Svi izbori (koliko puta)</option>' + yearOpts(null);
    document.getElementById('unMapYear').addEventListener('change', e => { _un.mapYear = e.target.value; renderUnMap(); });
    document.getElementById('unMethod').innerHTML =
        '<b>Kako se čita.</b> Utrka bez protukandidata je ona u kojoj je u prvom krugu nastupio samo jedan kandidat (i time je izabran). Načelnici, gradonačelnici i župani biraju se neposredno od 2009. '
        + 'Predlagatelji su stranke koje su kandidata predložile (DIP-ova arhiva); kandidat se broji uz prvu navedenu stranku, a kandidati grupe birača kao nezavisni. '
        + '„Bio/la na dužnosti” znači da je ista osoba pobijedila na prethodnim izborima u istom mjestu (za 2009. nema prethodnih neposrednih izbora). '
        + 'Izlaznost je zbroj glasača podijeljen zbrojem upisanih birača svih utrka iste vrste. '
        + 'Izborne jedinice 1993. i 1997.: dio vijeća i skupština biran je u jednomandatnim jedinicama. Za 1997. podaci su potpuni; izvješća iz 1993. za većinu općina navode samo izabranog, pa se ne zna je li imao protukandidata, i broj za 1993. vijeća je donja granica.';
    renderUnopposed();
    loadUnMap();
}

function unSummary(year) {
    const rows = _un.data.summary.filter(s => s.year === year && unKindOn(s.kind));
    return rows.reduce((a, s) => ({ races: a.races + s.races, unopposed: a.unopposed + s.unopposed }), { races: 0, unopposed: 0 });
}

function renderUnopposed() {
    renderUnTiles();
    renderUnChart();
    renderUnTurnout();
    renderUnParties();
    renderUnRepeat();
    renderUnList();
    renderUnMap();
    renderUnWards();
}

function renderUnTiles() {
    const d = _un.data;
    const first = d.years[0], last = d.years[d.years.length - 1];
    const a = unSummary(first), b = unSummary(last);
    const races = d.races.filter(r => unKindOn(r.kind));
    const later = races.filter(r => r.incumbent !== null);
    const inc = later.filter(r => r.incumbent).length;
    const t = d.turnout.filter(x => x.year === last && unKindOn(x.kind));
    // Općine first: nearly all such races are there.
    const tu = ['opcina', 'grad'].map(k => t.find(x => x.kind === k && x.unopposed != null)).find(Boolean);
    const top = d.repeat.find(p => races.some(r => r.person_id === p.person_id));
    const tile = (title, big, sub) => `<div class="col-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    document.getElementById('unTiles').innerHTML =
        tile(`Bez protukandidata ${last}.`, b.unopposed, `${unPct(b.unopposed, b.races)} od ${b.races} utrka; ${first}. ih je bilo ${a.unopposed}`)
        + tile('Ukupno od 2009.', races.length, `${new Set(races.map(r => r.person_id)).size} različitih osoba`)
        + tile('Već bili na dužnosti', unPct(inc, later.length), `${inc} od ${later.length} (od 2013.)`)
        + (tu ? tile(`Izlaznost ${last}.`, unTurn(tu.unopposed), `bez protukandidata, prema ${unTurn(tu.contested)} gdje je bilo više kandidata (${UN_KIND_SHORT[tu.kind].toLowerCase()})`)
            : tile('Najviše puta', top ? `${top.years.length}×` : '–', top ? `${unPerson(top)}, ${escapeHtml(docNameCase(top.places.join(', ')))}` : ''));
}

function renderUnChart() {
    const d = _un.data;
    const kinds = d.kinds.map(k => k.key).filter(unKindOn);
    const ds = kinds.map(k => ({
        label: d.kinds.find(x => x.key === k).label, backgroundColor: UN_KIND_COLORS[k], borderRadius: 3, borderSkipped: false,
        data: d.years.map(y => (d.summary.find(s => s.year === y && s.kind === k) || {}).unopposed || 0),
        totals: d.years.map(y => (d.summary.find(s => s.year === y && s.kind === k) || {}).races || 0),
    }));
    if (_un.charts.count) _un.charts.count.destroy();
    _un.charts.count = new Chart(document.getElementById('unChart'), {
        type: 'bar',
        data: { labels: d.years.map(y => `${y}.`), datasets: ds },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, grid: { color: '#eef0f3' } } },
            plugins: {
                legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                tooltip: { callbacks: { label: it => `${it.dataset.label}: ${it.raw} od ${it.dataset.totals[it.dataIndex]} (${unPct(it.raw, it.dataset.totals[it.dataIndex])})` } },
            },
        },
    });
}

function renderUnTurnout() {
    const d = _un.data;
    // Sum over the kinds shown: rebuild from the per-kind rates is not possible
    // without the electorates, so show one line pair per kind shown.
    const kinds = d.kinds.map(k => k.key).filter(k => unKindOn(k) && k !== 'zupanija');
    const ds = [];
    kinds.forEach(k => {
        ['unopposed', 'contested'].forEach(w => ds.push({
            label: `${UN_KIND_SHORT[k]}: ${w === 'unopposed' ? 'bez protukandidata' : 'više kandidata'}`,
            data: d.years.map(y => (d.turnout.find(t => t.year === y && t.kind === k) || {})[w] ?? null),
            borderColor: UN_TURNOUT_COLORS[w], backgroundColor: UN_TURNOUT_COLORS[w],
            borderDash: k === 'grad' ? [5, 4] : [], tension: 0.2, spanGaps: false, pointRadius: 4,
        }));
    });
    if (_un.charts.turnout) _un.charts.turnout.destroy();
    const empty = !ds.length;
    document.getElementById('unTurnoutNote').textContent = empty
        ? 'Nijedan župan nije bio izabran bez protukandidata, pa nema usporedbe.'
        : 'Puna linija: općine; isprekidana: gradovi. 2013. nijedan gradonačelnik nije bio sam.';
    if (empty) return;
    _un.charts.turnout = new Chart(document.getElementById('unTurnoutChart'), {
        type: 'line',
        data: { labels: d.years.map(y => `${y}.`), datasets: ds },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { y: { ticks: { callback: v => v + ' %' }, grid: { color: '#eef0f3' } }, x: { grid: { display: false } } },
            plugins: {
                legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                tooltip: { callbacks: { label: it => `${it.dataset.label}: ${unTurn(it.raw)}` } },
            },
        },
    });
}

function renderUnParties() {
    const d = _un.data;
    const counts = {};
    d.races.filter(r => unKindOn(r.kind)).forEach(r => {
        const c = counts[r.party] = counts[r.party] || { key: r.party, total: 0, by: {} };
        c.total++;
        c.by[r.year] = (c.by[r.year] || 0) + 1;
    });
    const rows = Object.values(counts).sort((a, b) => b.total - a.total);
    const label = k => d.party_labels[k] || k;
    const swatch = k => { const c = partyColor(label(k)); return c ? `<span class="sd-swatch d-inline-block me-1" style="background:${c}"></span>` : ''; };
    document.getElementById('unPartyHead').innerHTML = `<th>Prvi predlagatelj</th>${d.years.map(y => `<th class="text-end">${y}.</th>`).join('')}<th class="text-end">Ukupno</th>`;
    document.getElementById('unParties').innerHTML = rows.map(r => `<tr>
        <td>${swatch(r.key)}${escapeHtml(label(r.key))}</td>${d.years.map(y => `<td class="text-end">${r.by[y] || '<span class="text-muted">·</span>'}</td>`).join('')}<td class="text-end fw-semibold">${r.total}</td></tr>`).join('');
}

function renderUnRepeat() {
    const d = _un.data;
    const races = d.races.filter(r => unKindOn(r.kind));
    const rows = d.repeat.filter(p => races.filter(r => r.person_id === p.person_id).length > 1);
    document.getElementById('unRepeatCount').textContent = `${rows.length} osoba`;
    document.getElementById('unRepeat').innerHTML = rows.map(p => {
        const mine = races.filter(r => r.person_id === p.person_id).sort((a, b) => a.year - b.year);
        const last = mine[mine.length - 1];
        return `<tr><td>${unPerson(p)}</td><td>${unPlace(last)}</td>
            <td class="text-end fw-semibold">${mine.length}×</td><td>${mine.map(r => `${r.year}.`).join(', ')}</td>
            <td class="small text-muted">${escapeHtml(d.party_labels[last.party] || '')}</td></tr>`;
    }).join('') || '<tr><td colspan="5" class="text-muted">Nitko.</td></tr>';
}

function renderUnList() {
    const d = _un.data;
    const q = (document.getElementById('unListSearch').value || '').trim().toLowerCase();
    const rows = d.races.filter(r => unKindOn(r.kind) && (_un.listYear === 'sve' || r.year === _un.listYear)
        && (!q || `${r.place} ${r.name} ${r.county} ${r.nominators.join(' ')}`.toLowerCase().includes(q)));
    document.getElementById('unListCount').textContent = `${rows.length} ${rows.length === 1 ? 'utrka' : 'utrka'}`;
    document.getElementById('unList').innerHTML = rows.map(r => `<tr>
        <td class="text-nowrap">${r.year}.</td><td>${unPlace(r)}<div class="small text-muted">${UN_KIND_SHORT[r.kind]}${r.kind !== 'zupanija' ? ', ' + escapeHtml(docNameCase(r.county)) : ''}</div></td>
        <td>${unPerson(r)}${r.incumbent ? ' <span class="badge text-bg-light border" title="Pobijedio/la i na prethodnim izborima u istom mjestu">na dužnosti</span>' : ''}</td>
        <td class="small">${r.nominators.length ? r.nominators.map(n => escapeHtml(n)).join('<br>') : '<span class="text-muted">–</span>'}</td>
        <td class="text-end">${unNum(r.votes)}</td><td class="text-end">${unTurn(r.turnout)}</td></tr>`).join('')
        || '<tr><td colspan="6" class="text-muted">Nijedna utrka.</td></tr>';
}

async function loadUnMap() {
    const holder = document.getElementById('unMap');
    try {
        const shapes = await fetch('/static/hr_municipalities.json').then(r => r.json());
        holder.innerHTML = `<svg viewBox="${shapes.viewBox}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Karta općina i gradova koji su birali načelnika ili gradonačelnika bez protukandidata">${
            shapes.shapes.map(s => `<path d="${s.d}" data-id="${s.id ?? ''}" data-name="${escapeHtml(s.name)}"></path>`).join('')}</svg>`;
    } catch (e) {
        holder.innerHTML = '<div class="text-muted small">Karta trenutačno nije dostupna.</div>';
        return;
    }
    const svg = holder.querySelector('svg');
    const tip = document.getElementById('unMapTip');
    const wrap = holder.parentElement;
    svg.addEventListener('mousemove', e => {
        const path = e.target.closest('path');
        if (!path) { tip.style.display = 'none'; return; }
        const mine = unMuniRaces(path.dataset.id);
        tip.innerHTML = `<b>${escapeHtml(docNameCase(path.dataset.name))}</b><br>` + (mine.length
            ? mine.map(r => `${r.year}.: ${escapeHtml(docNameCase(r.name))}`).join('<br>')
            : 'Uvijek više kandidata.') + `<div class="text-muted mt-1" style="font-size:.72rem;">${tapWord()} stranicu mjesta</div>`;
        const box = wrap.getBoundingClientRect();
        tip.style.display = 'block';
        let x = e.clientX - box.left + 14;
        if (x + tip.offsetWidth > box.width) x = e.clientX - box.left - tip.offsetWidth - 14;
        tip.style.left = `${Math.max(0, x)}px`;
        tip.style.top = `${e.clientY - box.top + 14}px`;
    });
    svg.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
    touchPreview(svg, t => (t.closest && t.closest('path') ? t.closest('path').dataset.id : null), null,
        () => { tip.style.display = 'none'; });
    svg.addEventListener('click', e => {
        const id = parseInt(e.target.dataset && e.target.dataset.id, 10);
        if (!id || !activateModule('place', { pushState: false, focusInput: false })) return;
        openPlace(id, { push: true });
    });
    _un.muniReady = true;
    renderUnMap();
}

function unMuniRaces(id) {
    return _un.data.races.filter(r => String(r.place_id) === String(id) && unKindOn(r.kind)
        && (_un.mapYear === 'sve' || r.year === +_un.mapYear));
}

function renderUnMap() {
    if (!_un.muniReady) return;
    const all = _un.mapYear === 'sve';
    const counts = {};
    _un.data.races.forEach(r => {
        if (!r.place_id || !unKindOn(r.kind) || (!all && r.year !== +_un.mapYear)) return;
        counts[r.place_id] = (counts[r.place_id] || 0) + 1;
    });
    document.querySelectorAll('#unMap path').forEach(p => {
        const n = counts[p.dataset.id] || 0;
        p.style.fill = all ? UN_MAP_SCALE[Math.min(n, 5)] : (n ? UN_MAP_SCALE[4] : UN_MAP_SCALE[0]);
    });
    const places = Object.keys(counts).length;
    const tally = {};
    Object.values(counts).forEach(n => { tally[n] = (tally[n] || 0) + 1; });
    document.getElementById('unMapLegend').innerHTML = _un.kind === 'zupanija'
        ? '<div class="text-muted small">Nijedan župan nije izabran bez protukandidata.</div>'
        : all
            ? `<div class="fw-semibold mb-2">${places} općina i gradova barem jednom</div>`
              + [5, 4, 3, 2, 1].map(n => `<div class="map-legend-row"><i style="background:${UN_MAP_SCALE[n]}"></i><span>${n}× bez protukandidata</span><span>${tally[n] || 0}</span></div>`).join('')
              + `<div class="map-legend-row"><i style="background:${UN_MAP_SCALE[0]}"></i><span class="text-muted">uvijek više kandidata</span><span></span></div>`
            : `<div class="fw-semibold mb-2">${_un.mapYear}.</div><div class="map-legend-row"><i style="background:${UN_MAP_SCALE[4]}"></i><span>bez protukandidata</span><span>${places}</span></div>`
              + `<div class="map-legend-row"><i style="background:${UN_MAP_SCALE[0]}"></i><span class="text-muted">više kandidata</span><span></span></div>`;
}

function renderUnWards() {
    const d = _un.data;
    const label = { vijece: 'Općinska i gradska vijeća', skupstina: 'Županijske skupštine' };
    document.getElementById('unWardSummary').innerHTML = d.wards.map(w => `<tr>
        <td>${w.year}.</td><td>${label[w.kind]}</td><td class="text-end">${unNum(w.wards)}</td>
        <td class="text-end fw-semibold">${unNum(w.unopposed)}</td><td class="text-end">${w.winner_only > w.wards / 20 ? '<span class="text-muted" title="Za većinu jedinica izvješće navodi samo izabranog">nepoznato</span>' : unPct(w.unopposed, w.wards - w.winner_only)}</td>
        <td class="text-end${w.winner_only > 100 ? ' text-danger' : ' text-muted'}">${unNum(w.winner_only)}</td></tr>`).join('');
    document.getElementById('unWardRows').innerHTML = d.ward_rows.map(r => `<tr>
        <td>${r.year}.</td><td>${unPlace(r)}<div class="small text-muted">${r.kind === 'skupstina' ? 'skupština' : 'vijeće'}, ${r.ward}. jedinica</div></td>
        <td>${unPerson(r)}</td><td>${escapeHtml(r.party)}</td><td class="text-end">${unNum(r.votes)}</td></tr>`).join('');
}
