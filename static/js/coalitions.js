// Koalicije (Analitika): which parties ran on one list, election by election
// (/api/analytics/coalitions and /api/analytics/coalitions/<n>, webapp/coalitions.py).
// Part of the site script; the files share one global scope.

const CO_KIND_SHORT = { sabor: 'Sabor', sabor_zupanijski: 'ŽD', eu_parliament: 'EP', vijeca: 'Vijeća', local_county_assembly: 'Skupš.',
                        gradonacelnici: 'Nač.', zupani: 'Žup.' };
const CO_KIND_LONG = { sabor: 'Sabor', sabor_zupanijski: 'Županijski dom', eu_parliament: 'Europski parlament',
                       vijeca: 'gradska i općinska vijeća', local_county_assembly: 'županijske skupštine',
                       gradonacelnici: 'načelnici i gradonačelnici', zupani: 'župani' };
const CO_LED = '#1f3d6b', CO_PARTNER = '#8ea9cf';          // national: this party led / a partner led
const CO_PAGE = 25;
// pending: a party asked for before the page had loaded (openCoalitionsAt).
const _co = { ready: false, data: null, party: null, scope: 'national', detail: null, sel: null, all: false, pending: null };

const coLabel = n => ((_co.data && _co.data.labels[n]) || (_co.detail && _co.detail.labels[n]) || {}).label || `br. ${n}`;
const coName = n => ((_co.data && _co.data.labels[n]) || {}).name || '';
const coColor = n => MAP_PARTY_COLORS[coLabel(n).toUpperCase()] || '#adb5bd';
const coElectionLabel = (kind, year) => `${CO_KIND_LONG[kind]} ${year}.`;

// Koalicije on one party (the party page's "Svi partneri kroz vrijeme").
function openCoalitionsAt(n) {
    _co.pending = n;
    if (!activateModule('analytics-coalitions', { pushState: true, focusInput: false })) return;
    if (_co.data) { _co.pending = null; setCoParty(n); window.scrollTo(0, 0); }
}

async function initCoalitions() {
    if (_co.ready) return;
    _co.ready = true;
    const spinner = document.getElementById('coSpinner');
    spinner.classList.add('show');
    try {
        _co.data = await fetch('/api/analytics/coalitions').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('coArea').style.display = '';
    const sel = document.getElementById('coParty');
    sel.innerHTML = _co.data.parties.map(p => `<option value="${p.registry_number}">${escapeHtml(coLabel(p.registry_number))}`
        + `${coLabel(p.registry_number) !== coName(p.registry_number) ? ` · ${escapeHtml(coName(p.registry_number))}` : ''}</option>`).join('');
    sel.addEventListener('change', () => setCoParty(+sel.value));
    document.getElementById('coScope').addEventListener('click', e => {
        const b = e.target.closest('[data-co-scope]');
        if (!b) return;
        _co.scope = b.dataset.coScope;
        _co.sel = null;
        _co.all = false;
        document.querySelectorAll('#coScope button').forEach(x => x.classList.toggle('active', x === b));
        renderCoGrid();
    });
    // A party anywhere on the page (a grid row, a chip, a pair) becomes the one shown.
    document.getElementById('module-analytics-coalitions').addEventListener('click', e => {
        const a = e.target.closest('[data-co-party]');
        if (a) {
            e.preventDefault();
            setCoParty(+a.dataset.coParty);
            document.getElementById('coTitle').scrollIntoView({ behavior: 'smooth', block: 'center' });
            return;
        }
        const td = e.target.closest('td[data-co-cell]');
        if (td) { _co.sel = td.dataset.coCell; renderCoGrid(); return; }
        if (e.target.closest('#coAll')) { _co.all = !_co.all; renderCoGrid(); }
    });
    const elSel = document.getElementById('coElection');
    const national = _co.data.elections;
    elSel.innerHTML = national.slice().reverse().map(e => `<option value="${e.key}">${coElectionLabel(e.kind, e.year)}</option>`).join('');
    elSel.addEventListener('change', renderCoElection);
    renderCoElection();
    renderCoPairs();
    renderCoMethod();
    const first = _co.data.parties.find(p => coLabel(p.registry_number) === 'HSS') || _co.data.parties[0];
    const n = _co.pending || first.registry_number;
    _co.pending = null;
    await setCoParty(n);
}

async function setCoParty(n) {
    _co.party = n;
    _co.sel = null;
    _co.all = false;
    const sel = document.getElementById('coParty');
    if (![...sel.options].some(o => +o.value === n)) sel.add(new Option(coLabel(n), n));
    sel.value = String(n);
    const d = await fetch(`/api/analytics/coalitions/${n}`).then(r => r.json());
    if (_co.party !== n) return;
    _co.detail = d;
    renderCoGrid();
    renderCoElection();
}

function renderCoGrid() {
    const d = _co.detail;
    if (!d) return;
    const s = d[_co.scope];
    const me = d.registry_number;
    const local = _co.scope !== 'national';          // counts in the cells
    const exec = _co.scope === 'executive';
    document.getElementById('coTitle').textContent = `Partneri: ${coLabel(me)}${coName(me) && coName(me) !== coLabel(me) ? ` (${coName(me)})` : ''}`;
    const nLists = s.elections.reduce((a, e) => a + e.lists, 0);
    document.getElementById('coSub').textContent = !s.elections.length
        ? (exec ? 'Nije predložila nijednog kandidata za načelnika, gradonačelnika ili župana zajedno s drugom strankom.'
           : local ? 'Na lokalnim izborima nije bila ni na jednoj zajedničkoj listi za vijeće ili skupštinu.' : 'Na državnim izborima nije bila ni na jednoj zajedničkoj listi.')
        : exec
            ? `${nLists.toLocaleString('hr-HR')} kandidata za načelnika, gradonačelnika i župana predložila je s drugim strankama, s ${s.partners.length} partnera. Broj u polju: koliko su kandidata predložili zajedno.`
        : local
            ? `${nLists.toLocaleString('hr-HR')} zajedničkih lista za vijeća i skupštine, ${s.partners.length} partnera. Broj u polju: na koliko su lista bili zajedno.`
            : `Na ${s.elections.length} državnih izbora u koaliciji, s ${s.partners.length} partnera.${d.lineage ? ` Ranija registracija iste stranke: prikazano kao ${coLabel(me)}.` : ''}`;
    if (!s.elections.length) {
        document.getElementById('coGrid').innerHTML = '';
        document.getElementById('coLegend').innerHTML = '';
        document.getElementById('coDetail').innerHTML = '';
        return;
    }
    const max = Math.max(1, ...s.partners.flatMap(p => Object.values(p.cells).map(c => c[0])));
    const partners = _co.all ? s.partners : s.partners.slice(0, CO_PAGE);
    const head = `<tr><th></th>${s.elections.map(e => `<th title="${coElectionLabel(e.kind, e.year)}">${String(e.year).slice(2)}<small>${CO_KIND_SHORT[e.kind]}</small></th>`).join('')}</tr>`;
    const rows = partners.map(p => `<tr><th class="co-partner"><a href="#" data-co-party="${p.registry_number}" title="${escapeHtml(coName(p.registry_number))}">`
        + `<span class="co-swatch" style="background:${coColor(p.registry_number)}"></span>${escapeHtml(coLabel(p.registry_number))}</a></th>`
        + s.elections.map(e => {
            const c = p.cells[e.key];
            if (!c) return '<td class="none"></td>';
            const key = `${p.registry_number}|${e.key}`;
            const selCls = _co.sel === key ? ' sel' : '';
            if (local) {
                const a = 0.18 + 0.82 * Math.sqrt(c[0] / max);
                return `<td data-co-cell="${key}" class="${selCls.trim()}" style="background:rgba(31,61,107,${a.toFixed(2)});color:${a > 0.5 ? '#fff' : '#1f3d6b'}">${c[0]}</td>`;
            }
            return `<td data-co-cell="${key}" class="${selCls.trim()}" style="background:${c[1] ? CO_LED : CO_PARTNER}"></td>`;
        }).join('') + '</tr>').join('');
    document.getElementById('coGrid').innerHTML = `<table class="co-grid">${head}${rows}</table>`
        + (s.partners.length > CO_PAGE ? `<button type="button" class="btn btn-sm btn-link px-0" id="coAll">${_co.all ? 'Prikaži manje' : `Prikaži sve partnere (${s.partners.length})`}</button>` : '');
    document.getElementById('coLegend').innerHTML = local
        ? `<span class="co-swatch" style="background:rgba(31,61,107,.25)"></span>malo zajedničkih lista <span class="co-swatch ms-2" style="background:${CO_LED}"></span>mnogo`
        : `<span class="me-3"><span class="co-swatch" style="background:${CO_LED}"></span>lista koju je vodio ${escapeHtml(coLabel(me))}</span>`
          + `<span><span class="co-swatch" style="background:${CO_PARTNER}"></span>lista koju je vodio partner (ili treća stranka)</span>`;
    renderCoDetail();
}

// The cell clicked, in words.
function renderCoDetail() {
    const box = document.getElementById('coDetail');
    if (!_co.sel) { box.innerHTML = ''; return; }
    const [p, ek] = _co.sel.split('|');
    const s = _co.detail[_co.scope];
    const partner = s.partners.find(x => String(x.registry_number) === p);
    const e = s.elections.find(x => x.key === ek);
    if (!partner || !e) { box.innerHTML = ''; return; }
    const [n, led] = partner.cells[ek];
    const me = coLabel(_co.detail.registry_number), them = coLabel(+p);
    const where = coElectionLabel(e.kind, e.year);
    box.innerHTML = _co.scope === 'executive'
        ? `<b>${where}:</b> ${escapeHtml(me)} i ${escapeHtml(them)} zajedno predložili ${n} kandidata${led ? ` (${led} kao prvi predlagatelj ${escapeHtml(me)})` : ''}, od ${e.lists} koje je ${escapeHtml(me)} predložila s drugim strankama.`
        : _co.scope === 'local'
        ? `<b>${where}:</b> ${escapeHtml(me)} i ${escapeHtml(them)} zajedno na ${n} ${n === 1 ? 'listi' : 'lista'} (${led} ${led === 1 ? 'vodio' : 'vodili'} ${escapeHtml(me)}), od ${e.lists} koalicijskih lista ${escapeHtml(me)} na tim izborima.`
        : `<b>${where}:</b> ${escapeHtml(me)} i ${escapeHtml(them)} na istoj listi${led ? `, koju je vodio ${escapeHtml(me)}` : ''}. <a href="#" data-co-election="${ek}">Sve koalicije tih izbora</a>`;
    const a = box.querySelector('[data-co-election]');
    if (a) a.addEventListener('click', ev => {
        ev.preventDefault();
        document.getElementById('coElection').value = ek;
        renderCoElection();
        document.getElementById('coElection').closest('.card').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
}

function coChips(parties) {
    return parties.map((n, i) => `<span class="co-chip${i === 0 ? ' lead' : ''}${n === _co.party ? ' me' : ''}" data-co-party="${n}" title="${escapeHtml(coName(n))}${i === 0 ? ' · vodila listu' : ''}">`
        + `<i style="background:${coColor(n)}"></i>${escapeHtml(coLabel(n))}</span>`).join('');
}

function renderCoElection() {
    const key = document.getElementById('coElection').value;
    const e = _co.data.elections.find(x => x.key === key);
    if (!e) return;
    const pct = v => (v == null ? '–' : `${(v * 100).toLocaleString('hr-HR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`);
    document.getElementById('coElectionRows').innerHTML = e.coalitions.map(c => `<tr${_co.party && c.parties.includes(_co.party) ? ' class="table-warning"' : ''}>
        <td>${coChips(c.parties)}</td><td class="text-end text-nowrap">${pct(c.share)}</td><td class="text-end">${c.units}</td></tr>`).join('')
        || '<tr><td colspan="3" class="text-muted">Nijedna lista s dvije ili više stranaka.</td></tr>';
}

function renderCoPairs() {
    const short = ek => { const [k, y] = ek.split(':'); return `${CO_KIND_SHORT[k]} ${String(y).slice(2)}`; };
    document.getElementById('coPairs').innerHTML = _co.data.pairs.map(p => `<tr>
        <td>${coChips(p.parties)}</td>
        <td class="text-end" title="${p.national.map(short).join(', ')}">${p.national.length}</td>
        <td class="text-end">${p.local.toLocaleString('hr-HR')}</td>
        <td class="text-end">${p.executive.toLocaleString('hr-HR')}</td></tr>`).join('');
}

function renderCoMethod() {
    document.getElementById('coMethod').innerHTML =
        '<b>Kako se čita.</b> Stranke liste čitaju se iz njezina naziva, kao na stranicama stranaka: svaki dio naziva odvojen zarezom povezuje se sa strankom iz registra; prva navedena je vodila listu. Dio naziva koji nije stranka iz registra (nezavisni, grupe birača) ne računa se kao partner. '
        + 'Na izborima za Sabor ista koalicija u više izbornih jedinica broji se jednom, a udio je od svih glasova za liste; na lokalnim izborima koalicije se sklapaju mjesto po mjesto, pa se broje zajedničke liste za gradska i općinska vijeća i županijske skupštine. '
        + 'Za načelnike, gradonačelnike i župane (2009.–2025.) koalicija su stranke koje su zajedno predložile kandidata, iz arhive rezultata Državnog izbornog povjerenstva, redom kojim su navedene; broji se kandidat u prvom krugu. '
        + 'Ranija registracija iste stranke (SKH-SDP, SDPH) prikazuje se kao SDP. Samo prvi krug.';
}
