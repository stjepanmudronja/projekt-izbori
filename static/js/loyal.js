// Najvjerniji (Analitika): every politician's longest run of elections with
// one party, longest first (/api/analytics/najvjerniji, webapp/switchers.py).
// Part of the site script; the files share one global scope.

const LY_PAGE = 100;
const LY_KIND_SHORT = { sabor: 'Sabor', zd: 'Žup. dom', eu: 'EU', lokalni: 'Lokalni' };
// status: all / now (still standing) / gone (moved or stopped standing)
// focus: {party, person} to show and highlight once the page is ready (openLoyalAt).
const _ly = { ready: false, data: null, status: 'all', party: '', elected: true, shown: LY_PAGE, focus: null };

// Najvjerniji filtered to a party, scrolled to one politician's row (the
// medal's "N. najdulji niz" link on a politician's page).
function openLoyalAt(party, person) {
    _ly.focus = { party: String(party), person };
    if (!activateModule('analytics-loyal', { pushState: true, focusInput: false })) return;
    if (_ly.data) applyLoyalFocus();          // already loaded; else initLoyal does it
}

function applyLoyalFocus() {
    const f = _ly.focus;
    _ly.focus = null;
    const row = _ly.data.people.find(p => p.person_id === f.person);
    _ly.party = f.party;
    _ly.status = 'all';
    _ly.elected = !row || row.ever;
    const sel = document.getElementById('lyParty');
    if (![...sel.options].some(o => o.value === f.party)) sel.add(new Option(lyLabel(f.party), f.party));
    sel.value = f.party;
    document.getElementById('lyElected').checked = _ly.elected;
    document.getElementById('lySearch').value = '';
    document.querySelectorAll('#lyStatus button').forEach(x => x.classList.toggle('active', x.dataset.lyStatus === 'all'));
    const i = lyPeople().indexOf(row);
    _ly.shown = Math.max(LY_PAGE, i + 20);
    renderLoyal();
    const tr = document.querySelector(`#lyRows tr[data-person="${f.person}"]`);
    if (tr) {
        tr.classList.add('table-warning');
        tr.scrollIntoView({ block: 'center' });
    }
}

const lyLabel = k => (_ly.data.parties[k] || {}).label || k;
const lyColor = k => MAP_PARTY_COLORS[lyLabel(k).toUpperCase()] || '#adb5bd';

async function initLoyal() {
    if (_ly.ready) return;
    _ly.ready = true;
    const spinner = document.getElementById('lySpinner');
    spinner.classList.add('show');
    try {
        _ly.data = await fetch('/api/analytics/najvjerniji').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('lyArea').style.display = '';
    // Parties by how many people have their longest run with them.
    const count = {};
    _ly.data.people.forEach(p => { count[p.party] = (count[p.party] || 0) + 1; });
    const sel = document.getElementById('lyParty');
    sel.innerHTML = '<option value="">Sve stranke</option>' + Object.keys(count)
        .filter(k => count[k] >= 3 && k !== 'NEZ')
        .sort((a, b) => count[b] - count[a] || lyLabel(a).localeCompare(lyLabel(b), 'hr'))
        .map(k => `<option value="${escapeHtml(k)}">${escapeHtml(lyLabel(k))}</option>`).join('');
    const reset = () => { _ly.shown = LY_PAGE; renderLoyal(); };
    sel.addEventListener('change', () => { _ly.party = sel.value; reset(); });
    document.getElementById('lyElected').addEventListener('change', e => { _ly.elected = e.target.checked; reset(); });
    document.getElementById('lySearch').addEventListener('input', reset);
    document.getElementById('lyStatus').addEventListener('click', e => {
        const b = e.target.closest('[data-ly-status]');
        if (!b) return;
        _ly.status = b.dataset.lyStatus;
        document.querySelectorAll('#lyStatus button').forEach(x => x.classList.toggle('active', x === b));
        reset();
    });
    document.getElementById('lyMore').addEventListener('click', e => {
        if (e.target.closest('button')) { _ly.shown += LY_PAGE * 2; renderLoyalRows(); }
    });
    document.getElementById('lyRows').addEventListener('click', e => {
        const a = e.target.closest('[data-ly-reg]');
        if (!a) return;
        e.preventDefault();
        if (activateModule('parties', { pushState: false, focusInput: false })) openParty(+a.dataset.lyReg, { push: true });
    });
    renderLyMethod();
    if (_ly.focus) applyLoyalFocus();
    else renderLoyal();
}

const lyStanding = p => p.status === 'medal' || p.status === 'active';

// Everyone the filters keep, except the search box: the tiles count them.
function lyPeople() {
    return _ly.data.people.filter(p => (!_ly.elected || p.ever)
        && (!_ly.party || String(p.party) === _ly.party)
        && (_ly.status === 'all' || (_ly.status === 'now') === lyStanding(p)));
}

function renderLoyal() {
    renderLoyalTiles();
    renderLoyalRows();
}

function renderLoyalTiles() {
    const people = lyPeople();
    const medals = people.filter(p => p.status === 'medal').length;
    const top = people[0];
    const over20 = people.filter(p => p.to - p.from >= 20).length;
    const moved = people.filter(p => p.status === 'moved').length;
    const tile = (title, big, sub) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-3 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    document.getElementById('lyTiles').innerHTML =
        tile('Najdulji niz', top ? `${top.to - top.from} god.` : '–', top ? `${personLinkHtml(top.name, top.person_id)}, ${escapeHtml(lyLabel(top.party))} ${top.from}.–${top.to}.` : '')
        + tile('Dvadeset godina ili više', over20.toLocaleString('hr-HR'), 'od prvog do posljednjeg nastupa za istu stranku')
        + tile('Vjerni i danas', medals.toLocaleString('hr-HR'), `s medaljom: ${_ly.data.rule.years}+ godina, nastup u zadnjih ${_ly.data.rule.active}`)
        + tile('Otišli u drugu stranku', moved.toLocaleString('hr-HR'), 'nakon najduljeg niza');
}

function lyPartyHtml(k) {
    const p = _ly.data.parties[k] || {};
    const label = `<span class="sw-dot" style="background:${lyColor(k)}"></span>${escapeHtml(lyLabel(k))}`;
    return p.registry_number
        ? `<a href="#" data-ly-reg="${p.registry_number}" class="text-reset" title="${escapeHtml(p.name)}">${label}</a>`
        : `<span title="${escapeHtml(p.name || '')}">${label}</span>`;
}

function lyStatusHtml(p) {
    const she = p.gender === 'F';
    if (p.status === 'medal') return `<i class="bi bi-award-fill loyalty-gold me-1"></i>${she ? 'vjerna' : 'vjeran'}`;
    if (p.status === 'active') return '<span class="text-muted">i dalje nastupa</span>';
    if (p.status === 'moved') return `<i class="bi bi-arrow-right text-danger me-1"></i>${lyPartyHtml(p.next)}`;
    return `<span class="text-muted">bez nastupa od ${p.to}.</span>`;
}

function renderLoyalRows() {
    const q = partyFold(document.getElementById('lySearch').value);
    const all = lyPeople();
    const rows = q ? all.filter(p => partyFold(p.name).includes(q)) : all;
    document.getElementById('lyTitle').textContent = `Političari (${rows.length.toLocaleString('hr-HR')})`;
    // The rank is the place in the filtered list, ties sharing it.
    let rank = 0, prev = null;
    const ranks = new Map(all.map((p, i) => {
        const key = `${p.to - p.from}:${p.elections}`;
        if (key !== prev) { rank = i + 1; prev = key; }
        return [p, rank];
    }));
    document.getElementById('lyRows').innerHTML = rows.slice(0, _ly.shown).map(p => `<tr data-person="${p.person_id}">
        <td class="text-end text-muted">${ranks.get(p)}.</td>
        <td class="text-nowrap">${personLinkHtml(p.name, p.person_id)}${p.label ? ` <span class="text-muted small">${escapeHtml(p.label)}</span>` : ''}</td>
        <td class="text-nowrap">${lyPartyHtml(p.party)}</td>
        <td class="text-nowrap">${p.from}.–${p.to}. <span class="text-muted small">(${p.to - p.from} god.)</span></td>
        <td class="text-end text-nowrap">${p.elections}${p.won ? ` <span class="text-muted small" title="Od toga izabran/a">/ ${p.won}</span>` : ''}</td>
        <td class="small text-nowrap">${p.kinds.map(k => LY_KIND_SHORT[k]).join(', ')}</td>
        <td class="text-nowrap small">${lyStatusHtml(p)}</td></tr>`).join('')
        || '<tr><td colspan="7" class="text-muted">Nitko.</td></tr>';
    document.getElementById('lyMore').innerHTML = rows.length > _ly.shown
        ? `<button type="button" class="btn btn-sm btn-outline-secondary">Prikaži još (${(rows.length - _ly.shown).toLocaleString('hr-HR')})</button>` : '';
}

function renderLyMethod() {
    const r = _ly.data.rule;
    document.getElementById('lyMethod').innerHTML =
        `<b>Kako se čita.</b> Za svakog političara uzima se najdulji neprekinuti niz izbora na kojima je svaka lista imala istu stranku (barem ${r.min_elections} izbora), a stranka se čita kao u <a href="/prelasci" class="ly-switchers">Prelascima</a>: s liste za Sabor i Europski parlament, iz popisa zastupnika za 2003.–2011. i iz predlagatelja za načelnike, gradonačelnike i župane (2009.–2025.). `
        + `Godine su od prvog do posljednjeg nastupa u nizu; vijeća i skupštine nisu uključeni, jer kandidati na njihovim listama nisu poznati, pa niz može početi i ranije. Lokalni nastup na vlastitoj nezavisnoj listi ne prekida niz. `
        + `Medalja (${r.years} ili više godina, posljednji nastup u zadnjih ${r.active}) ista je kao na stranici političara. Osobe se povezuju po imenu, pa su zadano prikazani samo oni koji su barem jednom izabrani.`;
    document.querySelector('#lyMethod .ly-switchers').addEventListener('click', e => {
        e.preventDefault();
        activateModule('analytics-switchers', { pushState: true, focusInput: false });
    });
}
