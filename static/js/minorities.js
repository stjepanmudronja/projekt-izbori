// Manjinski zastupnici (Analitika): the Sabor's minority seats, 1992-2024
// (/api/analytics/manjine, /api/analytics/manjine/<group>/<year>/mjesta; webapp/minorities.py).
// Part of the site script; the files share one global scope.

const MN_COLOR = '#1f3d6b';
const MN_PLACES = 30;
const _mn = { ready: false, data: null, group: 'srpska', chart: null, seq: 0 };

const mnNum = v => (v == null ? '–' : v.toLocaleString('hr-HR'));
const mnPct = v => (v == null ? '–' : `${v.toLocaleString('hr-HR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`);

async function initMinorities() {
    if (_mn.ready) return;
    _mn.ready = true;
    const spinner = document.getElementById('mnSpinner');
    spinner.classList.add('show');
    try {
        _mn.data = await fetch('/api/analytics/manjine').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('mnArea').style.display = '';
    document.getElementById('mnGroups').innerHTML = _mn.data.groups.map(g =>
        `<button type="button" class="btn btn-sm btn-outline-primary${g.key === _mn.group ? ' active' : ''}" data-mn-group="${g.key}">${escapeHtml(g.label)}</button>`).join('');
    document.getElementById('mnGroups').addEventListener('click', e => {
        const b = e.target.closest('[data-mn-group]');
        if (!b) return;
        _mn.group = b.dataset.mnGroup;
        document.querySelectorAll('#mnGroups button').forEach(x => x.classList.toggle('active', x === b));
        renderMinority();
    });
    document.getElementById('mnYear').addEventListener('change', loadMinorityPlaces);
    document.getElementById('mnPlaces').addEventListener('click', e => {
        const a = e.target.closest('[data-mn-place]');
        if (!a) return;
        e.preventDefault();
        if (activateModule('place', { pushState: false, focusInput: false })) openPlace(+a.dataset.mnPlace, { push: true });
    });
    document.getElementById('mnMethod').innerHTML =
        '<b>Kako se čita.</b> Glasovi i kandidati iz rezultata DIP-a po biračkim mjestima (1992. i 1995. iz izvješća). Izabran je kandidat s najviše glasova; srpska manjina od 1995. bira tri zastupnika, pa svaki birač daje do tri glasa i glasova je više od glasača. '
        + 'Upisani birači i izlaznost poznati su do 2016., dok su pripadnici manjine bili na posebnom popisu; od 2020. DIP objavljuje samo broj glasača. Skupine manjina mijenjale su se: 1992. i 1995. rusinska, ukrajinska, njemačka i austrijska manjina birale su zajedno, a srpska 1992. nije imala posebnu jedinicu. '
        + 'Glasovi iz zagrebačkih izbornih jedinica računaju se kao Grad Zagreb, a glasovi iz inozemstva kao jedan redak.';
    renderMinority();
}

const mnElections = () => (_mn.data.elections[_mn.group] || []);
const mnGroup = () => _mn.data.groups.find(g => g.key === _mn.group);

function renderMinority() {
    const es = mnElections();
    const g = mnGroup();
    const last = es[es.length - 1];
    const tile = (title, big, sub) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    // Who won most often.
    const wins = {};
    es.forEach(e => e.candidates.filter(c => c.elected).forEach(c => {
        const k = c.person_id || c.name;
        (wins[k] = wins[k] || { c, n: 0, years: [] }).n++;
        wins[k].years.push(e.year);
    }));
    const top = Object.values(wins).sort((a, b) => b.n - a.n)[0];
    const peak = es.reduce((a, e) => (e.cast > (a ? a.cast : -1) ? e : a), null);
    document.getElementById('mnTiles').innerHTML =
        tile('Zastupnika u Saboru', g.seats, g.seats === 1 ? 'jedan, kandidat s najviše glasova' : 'tri, kandidati s najviše glasova (od 1995.)')
        + tile(`Glasovalo ${last ? last.year : ''}.`, last ? mnNum(last.cast) : '–', last && last.turnout != null ? `izlaznost ${mnPct(last.turnout)}` : 'broj upisanih se ne objavljuje')
        + tile('Najviše glasača', peak ? mnNum(peak.cast) : '–', peak ? `${peak.year}.` : '')
        + tile('Najčešće izabran', top ? personLinkHtml(top.c.name, top.c.person_id) : '–', top ? `${top.n} ${top.n === 1 ? 'put' : 'puta'}: ${top.years.join('., ')}.` : '');
    renderMinorityChart(es);
    document.getElementById('mnRows').innerHTML = es.slice().reverse().map(e => {
        const who = c => `${c.person_id ? personLinkHtml(c.name, c.person_id) : escapeHtml(c.name)}${c.list ? ` <span class="text-muted">(${escapeHtml(c.list)})</span>` : ''}`
            + ` <span class="text-muted text-nowrap">${mnNum(c.votes)}${c.share != null ? ` · ${mnPct(c.share * 100)}` : ''}</span>`;
        const won = e.candidates.filter(c => c.elected), rest = e.candidates.filter(c => !c.elected);
        return `<tr><td class="text-nowrap fw-semibold" title="${escapeHtml(e.district)}">${e.year}.</td>
            <td class="text-end">${mnNum(e.registered)}</td><td class="text-end">${mnNum(e.cast)}</td><td class="text-end">${mnPct(e.turnout)}</td>
            <td>${won.map(who).join('<br>')}</td>
            <td class="small">${rest.slice(0, 3).map(who).join('<br>')}${rest.length > 3 ? `<br><span class="text-muted">i još ${rest.length - 3}</span>` : ''}</td></tr>`;
    }).join('') || '<tr><td colspan="6" class="text-muted">Nema izbora.</td></tr>';
    const sel = document.getElementById('mnYear');
    sel.innerHTML = es.slice().reverse().map(e => `<option value="${e.year}">${e.year}.</option>`).join('');
    loadMinorityPlaces();
}

function renderMinorityChart(es) {
    if (_mn.chart) { _mn.chart.destroy(); _mn.chart = null; }
    document.getElementById('mnChartSub').textContent = 'Birači koji su glasovali na listiću za manjinske zastupnike'
        + (_mn.group === 'srpska' ? '; srpska manjina 1992. nije imala posebnu jedinicu.' : '.');
    _mn.chart = new Chart(document.getElementById('mnChart'), {
        type: 'bar',
        data: {
            labels: es.map(e => `${e.year}.`),
            datasets: [{ label: 'Glasovali', data: es.map(e => e.cast), backgroundColor: MN_COLOR, borderRadius: 4, maxBarThickness: 48 }],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: '#eef0f3' }, ticks: { callback: v => v.toLocaleString('hr-HR') } } },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: item => `Glasovali: ${mnNum(item.raw)}`,
                        afterLabel: item => { const e = es[item.dataIndex]; return e.turnout != null ? `Izlaznost: ${mnPct(e.turnout)} od ${mnNum(e.registered)} upisanih` : ''; },
                    },
                },
            },
        },
    });
}

async function loadMinorityPlaces() {
    const year = document.getElementById('mnYear').value;
    const body = document.getElementById('mnPlaces');
    if (!year) { body.innerHTML = ''; return; }
    const seq = ++_mn.seq;
    body.innerHTML = '<tr><td colspan="4" class="text-muted"><span class="spinner-border spinner-border-sm me-2"></span>Učitavam…</td></tr>';
    const d = await fetch(`/api/analytics/manjine/${_mn.group}/${year}/mjesta`).then(r => r.json());
    if (seq !== _mn.seq) return;
    if (d.error) { body.innerHTML = `<tr><td colspan="4" class="text-muted">${escapeHtml(d.error)}</td></tr>`; return; }
    document.getElementById('mnPlacesSub').textContent = `${year}.: ${mnNum(d.votes)} glasova iz ${mnNum(d.towns)} mjesta`
        + (d.towns > MN_PLACES ? `; prikazano prvih ${MN_PLACES}.` : '.');
    body.innerHTML = d.rows.slice(0, MN_PLACES).map(r => `<tr>
        <td>${r.id ? `<span class="tc-place" data-mn-place="${r.id}" title="Otvori stranicu mjesta">${escapeHtml(docNameCase(r.name))}</span>` : escapeHtml(r.name)}
            ${r.county ? `<span class="tc-sub">${escapeHtml(docPartyCase(r.county))}</span>` : ''}</td>
        <td class="text-end">${mnNum(r.votes)}</td><td class="text-end">${mnPct(r.share * 100)}</td><td class="text-end">${mnNum(r.stations)}</td></tr>`).join('');
}
