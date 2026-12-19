// Stranke: the official party register and one party's page.
// Part of the site script, split from templates/index.html; the files load
// in the order index.html lists them and share one global scope.

// ---- Općine i gradovi: one town's electoral history (/mjesto/439-klis) ----
// ---- Stranke: party register (/api/stranke) ----
let _partyLogoIndex = {};
let _parties = null, _partyShown = null, _partyChart = null, _partyStatus = '';
// Where the Stranke data comes from, under the list and every party page.
const PARTY_SOURCE_HTML = `<i class="bi bi-info-circle me-1"></i><b>Izvor:</b>
    podaci o strankama (naziv, kratica, sjedište, datum upisa i prestanka) iz
    <a href="https://registri-npo-mpu.gov.hr/#!stranke" target="_blank" rel="noopener">Registra političkih stranaka Republike Hrvatske</a>,
    koji vodi Ministarstvo pravosuđa, uprave i digitalne transformacije
    (<a href="https://data.gov.hr/ckan/dataset/registar-politickih-stranaka-republike-hrvatske" target="_blank" rel="noopener">otvoreni podaci, data.gov.hr</a>,
    Otvorena dozvola); izborni rezultati iz službenih izvješća
    <a href="https://www.izbori.hr/" target="_blank" rel="noopener">Državnog izbornog povjerenstva</a>.
    Stranka je povezana s izbornom listom prema nazivu ili kratici, pa male stranke koje nastupaju pod drugim imenom mogu nedostajati.`;
function partyPath(p) {
    return p ? `/stranke/${p.registry_number}-${urlSlug(p.short_name || p.name)}` : '/stranke';
}
const partyDate = iso => iso ? new Date(iso).toLocaleDateString('hr-HR', { day: 'numeric', month: 'numeric', year: 'numeric' }) : '-';
const partyStatusBadge = p => p.status === 'AKTIVAN'
    ? '<span class="party-status active">Aktivna</span>'
    : `<span class="party-status ceased">Prestala${p.status_on ? ' ' + partyDate(p.status_on) : ''}</span>`;

async function initPartiesModule() {
    if (_parties) return;
    const spinner = document.getElementById('partySpinner');
    spinner.classList.add('show');
    try {
        [_parties, _partyLogoIndex] = await Promise.all([fetch('/api/stranke').then(r => r.json()), loadPartyLogos()]);
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('partyListSource').innerHTML = PARTY_SOURCE_HTML;
    renderPartyColorTable();
    document.getElementById('partySearch').addEventListener('input', renderPartyList);
    document.getElementById('partyOnlyElections').addEventListener('change', renderPartyList);
    document.querySelectorAll('#partyStatusGroup button').forEach(b => b.addEventListener('click', () => {
        _partyStatus = b.dataset.status;
        document.querySelectorAll('#partyStatusGroup button').forEach(x => x.classList.toggle('active', x === b));
        renderPartyList();
    }));
    document.getElementById('partyRows').addEventListener('click', e => {
        const tr = e.target.closest('tr[data-reg]');
        if (tr) openParty(+tr.dataset.reg, { push: true });
    });
    renderPartyList();
}

function renderPartyList() {
    if (!_parties) return;
    const q = partyFold(document.getElementById('partySearch').value);
    const only = document.getElementById('partyOnlyElections').checked;
    const rows = _parties.filter(p =>
        (!_partyStatus || p.status === _partyStatus) && (!only || p.elections) &&
        (!q || partyFold(`${p.name} ${p.short_name} ${p.city}`).includes(q)))
        // Parties that stood in most elections first, then by name.
        .sort((a, b) => b.elections - a.elections || a.name.localeCompare(b.name, 'hr'));
    const active = rows.filter(p => p.status === 'AKTIVAN').length;
    document.getElementById('partyCount').textContent =
        `${rows.length} stranaka (${active} aktivnih, ${rows.length - active} prestalih)`;
    document.getElementById('partyRows').innerHTML = rows.map(p => `<tr data-reg="${p.registry_number}">
        <td class="party-logo-cell">${partyLogoHtml(_partyLogoIndex[p.registry_number], 'party-logo-sm')}</td>
        <td class="fw-semibold">${escapeHtml(p.name)}</td>
        <td>${escapeHtml(p.short_name || '')}</td>
        <td>${escapeHtml(p.city || '')}</td>
        <td>${partyDate(p.registered_on)}</td>
        <td>${partyStatusBadge(p)}</td>
        <td class="text-end">${p.elections ? `${p.elections} <small class="text-muted">(${p.first_year}.-${p.last_year}.)</small>` : '<small class="text-muted">-</small>'}</td>
    </tr>`).join('');
}

// ---- Boje i logotipi (above the list) ----
const partyLicense = l => (l.license_url
    ? `<a href="${escapeHtml(l.license_url)}" target="_blank" rel="noopener">${escapeHtml(l.license)}</a>` : escapeHtml(l.license));
function partyLogoCredit(d) {
    const l = _partyLogoIndex[d.registry_number];
    return l ? `<b>Logotip:</b> vlasništvo stranke; datoteka
        <a href="${escapeHtml(l.page)}" target="_blank" rel="noopener">${escapeHtml(l.title)}</a> s Wikimedia Commonsa,
        autor: ${escapeHtml(l.author)}, licenca: ${partyLicense(l)}.<br>` : '';
}
function renderPartyColorTable() {
    const byNumber = new Map(_parties.map(p => [p.registry_number, p]));
    const keyOf = p => partyColorKey(p.short_name) || partyColorKey(p.name);
    const wikidata = _parties.filter(p => PARTY_COLOR_WIKIDATA.includes(keyOf(p)) && !_partyLogoIndex[p.registry_number]);
    const logos = Object.keys(_partyLogoIndex).map(n => byNumber.get(+n)).filter(Boolean);
    const rows = [...logos, ...wikidata].sort((a, b) => b.elections - a.elections || a.name.localeCompare(b.name, 'hr'));
    document.getElementById('partyColorRows').innerHTML = rows.map(p => {
        const l = _partyLogoIndex[p.registry_number], key = keyOf(p);
        const dots = (PARTY_COLORS[key] || []).map(c => `<span class="party-color-dot" style="background:${c}" title="${c}"></span>`).join('');
        return `<tr><td>${partyLogoHtml(l, 'party-logo-sm')}</td>
            <td>${escapeHtml(p.name)}${p.short_name ? ` <span class="text-muted">(${escapeHtml(p.short_name)})</span>` : ''}</td>
            <td><span class="text-nowrap">${dots}</span>${PARTY_COLOR_WIKIDATA.includes(key) ? '<div class="text-muted">Wikidata</div>' : ''}</td>
            <td>${l ? `<a href="${escapeHtml(l.page)}" target="_blank" rel="noopener">${escapeHtml(l.title)}</a>` : '<span class="text-muted">nema logotipa na Commonsu</span>'}</td>
            <td>${l ? escapeHtml(l.author) : ''}</td><td class="text-nowrap">${l ? partyLicense(l) : ''}</td></tr>`;
    }).join('');
}
function partyFold(s) {
    return (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[Đđ]/g, 'd').toLowerCase().trim();
}

async function openParty(n, opts = {}) {
    await initPartiesModule();
    const spinner = document.getElementById('partySpinner');
    spinner.classList.add('show');
    let d;
    try {
        d = await fetch(`/api/stranke/${n}`).then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    if (d.error) { closeParty({ push: false }); return; }
    _partyShown = d;
    updateDocTitle();
    if (opts.push) history.pushState({ mod: 'parties' }, '', partyPath(d));
    renderPartyDetail(d);
}

function closeParty(opts = {}) {
    _partyShown = null;
    updateDocTitle();
    if (_partyChart) { _partyChart.destroy(); _partyChart = null; }
    document.getElementById('partyDetail').style.display = 'none';
    document.getElementById('partyControls').style.display = '';
    document.getElementById('partyListWrap').style.display = '';
    if (opts.push) history.pushState({ mod: 'parties' }, '', '/stranke');
}

function renderPartyDetail(d) {
    document.getElementById('partyControls').style.display = 'none';
    document.getElementById('partyListWrap').style.display = 'none';
    const box = document.getElementById('partyDetail');
    const won = h => h.municipalities_won
        ? `<br><small class="text-muted">prva lista u ${h.municipalities_won} ${h.municipalities_won % 10 === 1 && h.municipalities_won % 100 !== 11 ? 'mjestu' : 'mjesta'}</small>` : '';
    const rows = d.history.map(h => `<tr>
        <td>${h.year}.</td>
        <td>${escapeHtml(h.election_type)}${h.ran_as ? `<br><small class="text-muted" title="Pod ranijim nazivom: na stranici Snaga stranaka i na karti to je zasebna stranka.">kao: ${escapeHtml(h.ran_as)}</small>` : ''}</td>
        <td class="text-end">${h.led_lists ? `${formatNumber(h.led_votes)} <small class="text-muted">(${homePct(h.led_share)})</small>${won(h)}` : '<small class="text-muted">-</small>'}</td>
        <td class="text-end">${h.partner_lists ? `${h.partner_lists} ${[2, 3, 4].includes(h.partner_lists % 10) && ![12, 13, 14].includes(h.partner_lists % 100) ? 'liste' : 'lista'}` : '<small class="text-muted">-</small>'}</td>
        <td style="font-size:.8rem;">${h.top_list ? escapeHtml(h.top_list.replace(/\n/g, ', ')) : ''}</td>
    </tr>`).join('');
    box.innerHTML = `
        <button type="button" class="btn btn-sm btn-outline-secondary mb-3" id="partyBack"><i class="bi bi-arrow-left me-1"></i>Sve stranke</button>
        <div class="card p-3 mb-3">
            ${partyLogoHtml(_partyLogoIndex[d.registry_number], 'party-logo mb-2')}
            <div class="d-flex flex-wrap align-items-center gap-2 mb-1">
                <h4 class="fw-bold mb-0">${escapeHtml(d.name)}</h4>
                ${d.short_name ? `<span class="badge bg-dark">${escapeHtml(d.short_name)}</span>` : ''}
                ${partyStatusBadge(d)}
            </div>
            <div class="text-muted" style="font-size:.88rem;">
                Upisana u registar ${partyDate(d.registered_on)}${d.status !== 'AKTIVAN' && d.status_on ? ` · prestala ${partyDate(d.status_on)}` : ''}
                ${d.seat ? ` · sjedište: ${escapeHtml(d.seat)}` : ''} · registarski broj ${d.registry_number}
            </div>
        </div>
        ${d.history.length ? `
        <div class="card p-3 mb-3">
            <h6 class="fw-bold mb-2">Udio glasova lista koje je stranka predvodila</h6>
            <div style="position:relative; height:260px;"><canvas id="partyChart"></canvas></div>
        </div>
        <div class="card p-0 mb-4">
            <div class="p-3 pb-2"><h6 class="fw-bold mb-0">Na izborima (${d.elections})</h6>
                <small class="text-muted">Stranka je "predvodila" listu kad je na njoj navedena prva; udio je od svih glasova za liste na tim izborima.
                U koaliciji: liste na kojima je bila partner.</small></div>
            <div class="table-responsive"><table class="table table-sm mb-0">
                <thead><tr><th>Godina</th><th>Izbori</th><th class="text-end">Predvodila liste: glasovi (udio)</th>
                    <th class="text-end">U koaliciji</th><th>Lista s najviše glasova</th></tr></thead>
                <tbody>${rows}</tbody>
            </table></div>
        </div>` : `<div class="alert alert-light">Stranka nije pronađena ni na jednoj izbornoj listi u bazi.
            Male i lokalne stranke često nastupaju pod drugim nazivom ili samo u koaliciji.</div>`}
        <div id="partyPartners"></div>
        <div id="partyPeople"></div>
        <div class="party-source">${partyLogoCredit(d)}${PARTY_SOURCE_HTML}</div>`;
    box.style.display = '';
    document.getElementById('partyBack').addEventListener('click', () => closeParty({ push: true }));
    renderPartyChart(d);
    loadPartyPeople(d.registry_number);
    loadPartyPartners(d.registry_number);
}

// ---- Partneri: who the party ran with most (/api/analytics/coalitions/<n>) ----
// The top partners per scope; the whole grid is on Koalicije (openCoalitionsAt).
async function loadPartyPartners(n) {
    const box = document.getElementById('partyPartners');
    box.innerHTML = '';
    let d;
    try {
        d = await fetch(`/api/analytics/coalitions/${n}`).then(r => r.json());
    } catch (e) {
        return;
    }
    if (!document.getElementById('partyPartners') || !_partyShown || LINEAGE_OF(_partyShown.registry_number) !== d.registry_number) return;
    const label = k => (d.labels[k] || {}).label || `br. ${k}`;
    const name = k => (d.labels[k] || {}).name || '';
    const scopes = [
        ['national', 'Sabor, Europski parlament, Županijski dom', c => Object.keys(c).length, v => `${v} ${v === 1 ? 'izbori' : 'izbora'}`,
         c => Object.keys(c).map(k => `${CO_KIND_SHORT[k.split(':')[0]]} ${k.split(':')[1]}.`).join(', ')],
        ['local', 'Gradska i općinska vijeća, županijske skupštine', c => Object.values(c).reduce((a, x) => a + x[0], 0), v => `${v} ${v % 10 >= 2 && v % 10 <= 4 && (v % 100 < 12 || v % 100 > 14) ? 'liste' : 'lista'}`, null],
        ['executive', 'Kandidati za načelnika, gradonačelnika i župana', c => Object.values(c).reduce((a, x) => a + x[0], 0), v => `${v} kand.`, null],
    ];
    const cols = scopes.filter(([s]) => d[s].partners.length).map(([s, title, size, unit, tip]) => {
        const top = d[s].partners.map(p => ({ p, n: size(p.cells) })).sort((a, b) => b.n - a.n).slice(0, 6);
        return `<div class="col-md-4"><div class="small fw-semibold mb-1">${title}</div>
            ${top.map(({ p, n }) => `<div class="d-flex justify-content-between gap-2 small border-bottom py-1">
                <a href="#" class="party-people-party" data-reg="${p.registry_number}" title="${escapeHtml(name(p.registry_number))}">${escapeHtml(label(p.registry_number))}</a>
                <span class="text-muted text-nowrap"${tip ? ` title="${escapeHtml(tip(p.cells))}"` : ''}>${unit(n)}</span></div>`).join('')}
            <div class="small text-muted mt-1">${d[s].partners.length} partnera ukupno</div></div>`;
    });
    if (!cols.length) return;
    box.innerHTML = `<div class="card p-3 mb-3">
        <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
            <h6 class="fw-bold mb-0 me-auto">Partneri u koalicijama</h6>
            <a href="/koalicije" class="small party-coalitions-link" data-reg="${d.registry_number}">Svi partneri kroz vrijeme <i class="bi bi-arrow-right"></i></a>
        </div>
        <div class="row g-3">${cols.join('')}</div>
    </div>`;
}
// SKH-SDP and SDPH show as SDP's (webapp/switchers.py LINEAGE).
const LINEAGE_OF = n => ({ 1: 88, 48: 88, 70: 88 }[n] || n);

// ---- Vjernost i prelasci: the party's medal holders, who left and who joined ----
// /api/stranke/<n>/ljudi (webapp/switchers.py party_people), fetched after the
// page is drawn: the first read after a data change builds every party path.
// year: the election year a bar of the timeline picked (filters Otišli / Došli).
const _pp = { data: null, tab: 'loyal', elected: true, n: null, year: null, chart: null };
const PP_COLORS = { joined: '#0c8599', left: '#e8590c' };      // as Ponovni izbor's won / lost

async function loadPartyPeople(n) {
    _pp.n = n;
    const box = document.getElementById('partyPeople');
    box.innerHTML = '<div class="card p-3 mb-3 text-muted small"><span class="spinner-border spinner-border-sm me-2"></span>Učitavam vjernost i prelaske…</div>';
    let d;
    try {
        d = await fetch(`/api/stranke/${n}/ljudi`).then(r => r.json());
    } catch (e) {
        box.innerHTML = '';
        return;
    }
    if (_pp.n !== n || !document.getElementById('partyPeople')) return;
    _pp.data = d;
    _pp.year = null;
    if (!d.loyal.length && !d.left.length && !d.joined.length) { box.innerHTML = ''; return; }
    renderPartyPeople();
}

function renderPartyPeople() {
    const d = _pp.data;
    const box = document.getElementById('partyPeople');
    const pick = rows => rows.filter(r => !_pp.elected || r.elected);
    const loyal = pick(d.loyal), left = pick(d.left), joined = pick(d.joined);
    const tabs = [['loyal', 'Vjerni stranci', loyal.length, 'bi-award-fill'],
                  ['left', 'Otišli', left.length, 'bi-box-arrow-right'],
                  ['joined', 'Došli', joined.length, 'bi-box-arrow-in-right']];
    const party = p => p.registry_number
        ? `<a href="#" class="party-people-party" data-reg="${p.registry_number}" title="${escapeHtml(p.name)}">${escapeHtml(p.label)}</a>`
        : `<span title="${escapeHtml(p.name)}">${escapeHtml(p.label)}</span>`;
    const who = r => `${personLinkHtml(r.name, r.person_id)}${r.label ? ` <span class="text-muted small">${escapeHtml(r.label)}</span>` : ''}`;
    let body;
    if (_pp.tab === 'loyal') {
        body = loyal.length ? `<table class="table table-sm mb-0"><thead><tr><th>Političar</th><th>Uz stranku</th><th class="text-end">Izbora</th><th>Prije</th></tr></thead><tbody>
            ${loyal.slice(0, 200).map(r => `<tr><td>${who(r)} <i class="bi bi-award-fill ${r.kind === 'career' ? 'loyalty-gold' : 'text-secondary'}" title="${r.kind === 'career' ? 'Cijelu karijeru' : 'Od ' + r.from + '.'}"></i></td>
                <td>${r.from}.–${r.to}.</td><td class="text-end">${r.elections}</td>
                <td class="small text-muted">${r.before ? escapeHtml(r.before) : 'cijelu karijeru'}</td></tr>`).join('')}
            </tbody></table>${loyal.length > 200 ? `<div class="small text-muted p-2">Prikazano prvih 200 od ${loyal.length}.</div>` : ''}`
            : '<div class="text-muted small p-3">Nitko.</div>';
    } else {
        const rows = (_pp.tab === 'left' ? left : joined).filter(r => !_pp.year || r.year === _pp.year);
        const by = {};
        rows.forEach(r => { const k = r.party.label; (by[k] = by[k] || { p: r.party, n: 0 }).n++; });
        const chips = Object.values(by).sort((a, b) => b.n - a.n || a.p.label.localeCompare(b.p.label, 'hr')).slice(0, 12)
            .map(x => `<span class="badge text-bg-light border me-1 mb-1">${escapeHtml(x.p.label)} <b>${x.n}</b></span>`).join('');
        const yearBadge = _pp.year ? `<span class="badge text-bg-primary me-2 mb-1" role="button" id="ppYear" title="Prikaži sve godine">${_pp.year}. <i class="bi bi-x"></i></span>` : '';
        body = rows.length ? `<div class="px-3 pt-2">${yearBadge}${chips}</div><table class="table table-sm mb-0"><thead><tr><th>Političar</th><th>Godina</th>
            <th>${_pp.tab === 'left' ? 'Prešao/la u' : 'Došao/la iz'}</th></tr></thead><tbody>
            ${rows.slice(0, 200).map(r => `<tr><td>${who(r)}</td><td>${r.year}.</td><td>${party(r.party)}</td></tr>`).join('')}
            </tbody></table>${rows.length > 200 ? `<div class="small text-muted p-2">Prikazano prvih 200 od ${rows.length}.</div>` : ''}`
            : `<div class="text-muted small p-3">${yearBadge}Nitko.</div>`;
    }
    const timeline = left.length + joined.length ? `<div class="mt-3">
            <div class="small fw-semibold">Došli i otišli po izborima <span class="fw-normal text-muted">· ${matchMedia('(hover: none)').matches ? 'dodirni' : 'klikni'} stupac za te ljude</span></div>
            <div class="pp-chart"><canvas id="ppChart" role="img" aria-label="Broj političara koji su došli u stranku i otišli iz nje, po izbornim godinama"></canvas></div>
        </div>` : '';
    if (_pp.chart) { _pp.chart.destroy(); _pp.chart = null; }
    box.innerHTML = `<div class="card p-0 mb-3">
        <div class="p-3 pb-2">
            <div class="d-flex flex-wrap align-items-center gap-2">
                <h6 class="fw-bold mb-0 me-auto">Vjernost i prelasci</h6>
                <div class="form-check form-switch mb-0 small">
                    <input class="form-check-input" type="checkbox" id="ppElected" ${_pp.elected ? 'checked' : ''}>
                    <label class="form-check-label" for="ppElected">samo barem jednom izabrani</label>
                </div>
            </div>
            <small class="text-muted">Vjerni: medalja vjernosti — ista stranka posljednjih deset godina, i dalje na izborima (zlatna: cijelu karijeru).
            Otišli i došli: prelasci kao na stranici <a href="/prelasci" class="pp-switchers">Prelasci</a>, iz lista na izborima za Sabor i Europski parlament, popisa zastupnika i predlagatelja načelnika, gradonačelnika i župana (2009.–2025.).
            ${d.lineage ? `Ranija registracija iste stranke: prikazano kao ${escapeHtml(d.label)}.` : ''}</small>
            ${timeline}
            <div class="btn-group btn-group-sm mt-2" id="ppTabs">${tabs.map(([k, t, n, icon]) =>
                `<button type="button" class="btn btn-outline-secondary${_pp.tab === k ? ' active' : ''}" data-pp-tab="${k}"><i class="bi ${icon} me-1"></i>${t} (${n.toLocaleString('hr-HR')})</button>`).join('')}</div>
        </div>
        <div class="table-responsive party-people-table">${body}</div>
    </div>`;
    if (timeline) renderPartyTimeline(left, joined);
}

// Joined above the line, left below, one pair of bars per election year (the
// year of the list they stood on after the move). A bar opens its people.
function renderPartyTimeline(left, joined) {
    const years = [...new Set([...left, ...joined].map(r => r.year))].sort((a, b) => a - b);
    const at = (rows, y) => rows.filter(r => r.year === y);
    const names = rows => {
        const n = rows.map(r => `${r.name} (${r.party.label})`);
        return n.length > 6 ? [...n.slice(0, 6), `… i još ${n.length - 6}`] : n;
    };
    const ds = (key, label, rows, sign) => ({
        label, key, backgroundColor: PP_COLORS[key], borderRadius: 4, borderSkipped: false,
        data: years.map(y => sign * at(rows, y).length), rows: years.map(y => at(rows, y)),
        barPercentage: 0.7, categoryPercentage: 0.8,
    });
    _pp.chart = new Chart(document.getElementById('ppChart'), {
        type: 'bar',
        data: { labels: years.map(y => `${y}.`), datasets: [ds('joined', 'Došli', joined, 1), ds('left', 'Otišli', left, -1)] },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: {
                x: { stacked: true, grid: { display: false } },
                y: { stacked: true, ticks: { precision: 0, callback: v => Math.abs(v) }, grid: { color: c => (c.tick.value === 0 ? '#adb5bd' : '#eef0f3') } },
            },
            plugins: {
                legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                tooltip: {
                    callbacks: {
                        label: item => `${item.dataset.label}: ${Math.abs(item.raw)}`,
                        afterLabel: item => names(item.dataset.rows[item.dataIndex]),
                    },
                },
            },
            onHover: (e, els) => { e.native.target.style.cursor = els.length ? 'pointer' : ''; },
            onClick: (e, els) => {
                if (!els.length) return;
                const { datasetIndex, index } = els[0];
                _pp.tab = _pp.chart.data.datasets[datasetIndex].key;
                _pp.year = years[index];
                // After Chart.js is done with this click: the redraw destroys the chart.
                setTimeout(() => {
                    renderPartyPeople();
                    document.querySelector('#partyPeople .party-people-table').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                });
            },
        },
    });
}

document.addEventListener('click', e => {
    const t = e.target.closest('[data-pp-tab]');
    if (t) { _pp.tab = t.dataset.ppTab; renderPartyPeople(); return; }
    if (e.target.closest('#ppYear')) { _pp.year = null; renderPartyPeople(); return; }
    const a = e.target.closest('.party-people-party');
    if (a) { e.preventDefault(); openParty(+a.dataset.reg, { push: true }); return; }
    const co = e.target.closest('.party-coalitions-link');
    if (co) { e.preventDefault(); openCoalitionsAt(+co.dataset.reg); return; }
    const s = e.target.closest('.pp-switchers');
    if (s) { e.preventDefault(); activateModule('analytics-switchers', { pushState: true, focusInput: false }); }
});
document.addEventListener('change', e => {
    if (e.target.id === 'ppElected') { _pp.elected = e.target.checked; renderPartyPeople(); }
});

function renderPartyChart(d) {
    if (_partyChart) { _partyChart.destroy(); _partyChart = null; }
    const canvas = document.getElementById('partyChart');
    if (!canvas) return;
    const series = [['Parlamentarni izbori', '#1f4ea8'], ['Izbori za Europski parlament', '#f39200'],
                    ['Gradska i općinska vijeća', '#00a676'], ['Županijska skupština', '#8e44ad']];
    const years = [...new Set(d.history.filter(h => h.led_share != null).map(h => h.year))].sort((a, b) => a - b);
    const datasets = series.map(([type, color]) => ({
        label: type, borderColor: color, backgroundColor: color, spanGaps: true, tension: .2, pointRadius: 4,
        data: years.map(y => { const h = d.history.find(x => x.year === y && x.election_type === type); return h ? h.led_share : null; }),
    })).filter(ds => ds.data.some(v => v != null));
    if (!datasets.length) { canvas.closest('.card').style.display = 'none'; return; }
    _partyChart = new Chart(canvas, {
        type: 'line',
        data: { labels: years.map(y => `${y}.`), datasets },
        options: { responsive: true, maintainAspectRatio: false,
                   plugins: { tooltip: { callbacks: { label: c => `${c.dataset.label}: ${homePct(c.parsed.y)}` } } },
                   scales: { y: { beginAtZero: true, ticks: { callback: v => `${v} %` } } } },
    });
}
