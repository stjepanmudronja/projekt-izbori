// Ponovni izbor, Sabor and Europski parlament: who is elected again
// (/api/analytics/incumbency/parlament; webapp/incumbency_national.py).
// The page's Lokalno / Sabor / Europski parlament switch lives here too.
// Part of the site script; the files share one global scope.

const INC_PARL_COLORS = { won: INC_COLORS.won, lost: INC_COLORS.lost, did_not_run: INC_COLORS.did_not_run, not_reelected: '#74c0fc' };
const INC_PARL_LABELS = {
    won: 'Ponovno izabran/a', lost: 'Kandidirao/la se, nije izabran/a',
    did_not_run: 'Nije se kandidirao/la', not_reelected: 'Nije ponovno izabran/a',
};
const _incp = { data: null, scope: 'lokalno', pair: null, outcome: 'sve', chart: null };

function incParlSetup() {
    document.getElementById('incScope').addEventListener('click', e => {
        const b = e.target.closest('[data-inc-scope]');
        if (b) setIncScope(b.dataset.incScope);
    });
    document.getElementById('incParlYear').addEventListener('change', e => { _incp.pair = +e.target.value; renderIncParlPair(); });
    document.getElementById('incParlSearch').addEventListener('input', renderIncParlPeople);
    document.getElementById('incParlOutcome').addEventListener('click', e => {
        const b = e.target.closest('[data-outcome]');
        if (!b) return;
        _incp.outcome = b.dataset.outcome;
        renderIncParlPeople();
    });
}

async function setIncScope(scope) {
    _incp.scope = scope;
    document.querySelectorAll('#incScope button').forEach(b => {
        const on = b.dataset.incScope === scope;
        b.classList.toggle('active', on);
        b.classList.toggle('btn-primary', on);
        b.classList.toggle('btn-outline-primary', !on);
    });
    const local = scope === 'lokalno';
    document.getElementById('incKind').style.display = local ? '' : 'none';
    document.getElementById('incArea').style.display = local && _inc.data ? '' : 'none';
    document.getElementById('incParlArea').style.display = 'none';
    if (local) return;
    if (!_incp.data) {
        const spinner = document.getElementById('incSpinner');
        spinner.classList.add('show');
        try {
            _incp.data = await fetch('/api/analytics/incumbency/parlament').then(r => r.json());
        } finally {
            spinner.classList.remove('show');
        }
    }
    if (_incp.scope !== scope) return;
    document.getElementById('incParlArea').style.display = '';
    const pairs = incParlPairs();
    const usable = pairs.filter(p => !p.missing);
    _incp.pair = usable[usable.length - 1].year;
    _incp.outcome = 'sve';
    document.getElementById('incParlYear').innerHTML = usable.slice().reverse()
        .map(p => `<option value="${p.year}">${p.previous}. → ${p.year}.</option>`).join('');
    renderIncParl();
}

const incParlKind = () => _incp.data[_incp.scope];
const incParlPairs = () => incParlKind().pairs;
const incParlWho = () => (_incp.scope === 'eu' ? 'zastupnika u Europskom parlamentu' : 'zastupnika');

function renderIncParl() {
    renderIncParlTiles();
    renderIncParlChart();
    renderIncParlPair();
    renderIncParlVets();
    const sabor = _incp.scope === 'sabor';
    document.getElementById('incParlMethod').innerHTML =
        '<b>Kako se čita.</b> Izabrani na jednim izborima uspoređeni su s izabranima na sljedećima, po osobi. '
        + (sabor
            ? 'Sabor: 1990. su sva tri vijeća zajedno, 1992.–2011. popisi izabranih zastupnika, a od 2015. mandati izračunati iz glasova, kako su izabrani, prije zamjena (ministri, gradonačelnici i drugi kojima mandat miruje računaju se kao izabrani). Za 2000. nema imena izabranih, pa se 1995. → 2000. i 2000. → 2003. ne mogu usporediti. Je li se netko kandidirao pa izgubio znamo samo od 2015., kad su objavljeni svi kandidati na listama; prije toga samo je li ponovno izabran. '
            : 'Europski parlament: zastupnici kako su izabrani (popis mandata), a kandidati sa svih lista. ')
        + 'Stranka je prva navedena stranka liste na kojoj je osoba izabrana (koalicije se broje uz nositelja). Osobe su povezane po imenu, pa se rijetko dvije osobe istog imena mogu brojati kao jedna.';
}

function renderIncParlTiles() {
    const pairs = incParlPairs().filter(p => !p.missing);
    const last = pairs[pairs.length - 1];
    const vets = incParlKind().veterans;
    const tile = (title, big, sub, color) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100 inc-tile" style="border-left:4px solid ${color};">
        <div class="small text-muted">${title}</div><div class="fs-3 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    const top = vets[0];
    document.getElementById('incParlTiles').innerHTML =
        tile(`Ponovno izabrani ${last.year}.`, incPct(last.won, last.members), `${last.won} od ${last.members} ${incParlWho()} izabranih ${last.previous}.`, INC_COLORS.won)
        + tile(`Kandidirali se, nisu izabrani`, String(last.lost), `${incPct(last.lost, last.members)} izabranih ${last.previous}.`, INC_COLORS.lost)
        + tile(`Nisu se kandidirali ${last.year}.`, String(last.did_not_run), `${incPct(last.did_not_run, last.members)} izabranih ${last.previous}.`, INC_COLORS.did_not_run)
        + tile('Izabran/a najviše puta', top ? `${top.years.length}×` : '–',
            top ? `${personLinkHtml(docNameCase(top.name), top.person_id)}, ${top.years[0]}.–${top.years[top.years.length - 1]}.` : '', '#3b5bdb');
}

function renderIncParlChart() {
    const pairs = incParlPairs();
    const keys = ['won', 'lost', 'did_not_run', 'not_reelected'];
    const ds = keys.map(k => ({
        label: INC_PARL_LABELS[k], key: k, backgroundColor: INC_PARL_COLORS[k], borderRadius: 3, borderSkipped: false,
        data: pairs.map(p => (p.missing || !p.members ? null : p[k] / p.members * 100)),
    })).filter(d => d.data.some(v => v));
    if (_incp.chart) _incp.chart.destroy();
    _incp.chart = new Chart(document.getElementById('incParlChart'), {
        type: 'bar',
        data: { labels: pairs.map(p => `${p.previous}. → ${p.year}.`), datasets: ds },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { x: { stacked: true, grid: { display: false } },
                      y: { stacked: true, min: 0, max: 100, ticks: { callback: v => v + ' %' }, grid: { color: '#eef0f3' } } },
            plugins: {
                legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } },
                tooltip: {
                    callbacks: {
                        label: it => { const p = pairs[it.dataIndex]; return `${it.dataset.label}: ${p[it.dataset.key]} od ${p.members} (${incPct(p[it.dataset.key], p.members)})`; },
                        footer: items => { const p = pairs[items[0].dataIndex]; return `${p.year}. izabrano ${p.elected}, od toga ${p.new} novih (nisu izabrani ${p.previous}.)`; },
                    },
                },
            },
            onClick: (e, els) => {
                if (!els.length) return;
                const p = pairs[els[0].index];
                if (p.missing) return;
                _incp.pair = p.year;
                document.getElementById('incParlYear').value = p.year;
                renderIncParlPair();
            },
        },
    });
    const missing = pairs.filter(p => p.missing);
    document.getElementById('incParlChartNote').textContent = 'Postotak izabranih na prethodnim izborima. Klik na stupac otvara te izbore ispod.'
        + (missing.length ? ' 1995. → 2000. i 2000. → 2003. nedostaju: za 2000. nema imena izabranih.' : '')
        + (_incp.scope === 'sabor' ? ' Do 2011. ne zna se tko se kandidirao pa izgubio (svijetloplavo).' : '');
}

function incParlBar(won, members) {
    const w = members ? won / members * 100 : 0;
    return `<div class="progress" style="height:8px;" title="${incPct(won, members)}"><div class="progress-bar" style="width:${w}%;background:${INC_COLORS.won}"></div></div>`;
}

function renderIncParlPair() {
    const p = incParlPairs().find(x => x.year === _incp.pair);
    const rows = list => list.map(r => `<tr><td>${r.label !== undefined ? incParlParty(r.label) : escapeHtml(r.district)}</td>
        <td class="text-end">${r.members}</td><td class="text-end fw-semibold">${r.won} <span class="text-muted fw-normal">(${incPct(r.won, r.members)})</span></td>
        <td>${incParlBar(r.won, r.members)}</td></tr>`).join('');
    document.getElementById('incParlParties').innerHTML = rows(p.by_party);
    const hasDistricts = p.by_district.length > 0;
    document.getElementById('incParlDistrictCol').style.display = hasDistricts ? '' : 'none';
    document.getElementById('incParlDistricts').innerHTML = rows(p.by_district);
    const outcomes = ['sve', ...['won', 'lost', 'did_not_run', 'not_reelected'].filter(k => p[k])];
    if (!outcomes.includes(_incp.outcome)) _incp.outcome = 'sve';
    document.getElementById('incParlOutcome').innerHTML = outcomes.map(k =>
        `<button type="button" class="btn btn-outline-secondary${k === _incp.outcome ? ' active' : ''}" data-outcome="${k}">${k === 'sve' ? 'Svi' : INC_PARL_LABELS[k]} (${k === 'sve' ? p.members : p[k]})</button>`).join('');
    renderIncParlPeople();
}

function incParlParty(label) {
    const c = partyColor(label);
    return `${c ? `<span class="sd-swatch d-inline-block me-1" style="background:${c}"></span>` : ''}${escapeHtml(label)}`;
}

function renderIncParlPeople() {
    const p = incParlPairs().find(x => x.year === _incp.pair);
    if (!p) return;
    document.querySelectorAll('#incParlOutcome button').forEach(b => b.classList.toggle('active', b.dataset.outcome === _incp.outcome));
    const q = (document.getElementById('incParlSearch').value || '').trim().toLowerCase();
    const list = p.people.filter(r => (_incp.outcome === 'sve' || r.outcome === _incp.outcome)
        && (!q || `${r.name} ${r.party} ${r.district || ''}`.toLowerCase().includes(q)));
    const hasDistricts = p.people.some(r => r.district);
    document.getElementById('incParlDistrictHead').style.display = hasDistricts ? '' : 'none';
    document.getElementById('incParlPeopleCount').textContent = `${p.previous}. → ${p.year}. · ${list.length}`;
    document.getElementById('incParlPeople').innerHTML = list.map(r => `<tr>
        <td>${personLinkHtml(docNameCase(r.name), r.person_id)}</td><td>${incParlParty(r.party)}</td>
        ${hasDistricts ? `<td>${escapeHtml(r.district || '')}</td>` : ''}
        <td><span class="badge" style="background:${INC_PARL_COLORS[r.outcome]};${r.outcome === 'did_not_run' || r.outcome === 'not_reelected' ? 'color:#212529;' : ''}">${INC_PARL_LABELS[r.outcome]}</span>${r.party_now && r.party_now !== r.party ? ` <span class="small text-muted">sada na listi: ${escapeHtml(r.party_now)}</span>` : ''}</td></tr>`).join('')
        || '<tr><td colspan="4" class="text-muted">Nitko.</td></tr>';
}

function renderIncParlVets() {
    const vets = incParlKind().veterans;
    document.getElementById('incParlVetCount').textContent = `tri ili više puta · ${vets.length}`;
    document.getElementById('incParlVets').innerHTML = vets.map(v => `<tr>
        <td>${personLinkHtml(docNameCase(v.name), v.person_id)}${v.sitting ? ' <span class="badge text-bg-light border">izabran/a zadnji put</span>' : ''}</td>
        <td class="text-end fw-semibold">${v.years.length}×</td><td>${v.years.map(y => `${y}.`).join(', ')}</td><td>${incParlParty(v.party)}</td></tr>`).join('');
}
