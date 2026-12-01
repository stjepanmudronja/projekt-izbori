// Pokrivenost podataka (Analitika): what the database holds for every
// election and what is missing (/api/analytics/coverage, webapp/coverage.py).
// Part of the site script; the files share one global scope.

// Level of detail, finest first, in one hue: the darker, the finer.
const COV_LEVELS = {
    station: { label: 'biračka mjesta', color: '#1f3d6b' },
    municipality: { label: 'grad / općina', color: '#4f74a8' },
    county: { label: 'županija', color: '#8ea9cf' },
    unit: { label: 'izborna jedinica', color: '#8ea9cf' },
    national: { label: 'samo država', color: '#cfdbeb' },
};
const COV_CANDIDATES = {
    all: ['●', 'svi kandidati'],
    some: ['◐', 'dio kandidata'],
    holders: ['○', 'samo nositelji lista'],
    none: ['', 'bez kandidata'],
};
const COV_ELECTED = { roster: 'popis zastupnika', mandates: 'popis zastupnika (EP)', results: 'iz rezultata' };
// Where a cell's click opens the election (izlNavigateTo category), by kind;
// the Sabor page has the ordinary years from 2000 on.
const COV_OPEN = {
    presidential: y => y >= 2000 && 'predsjednicki', sabor: y => y >= 2000 && 'sabor', eu: () => 'eu',
    exec: () => 'lokalni', deputy: () => 'lokalni', councils: () => 'lokalni', assemblies: () => 'lokalni', wards: () => 'lokalni',
};
const _cov = { ready: false, data: null, sel: null };

async function initCoverage() {
    if (_cov.ready) return;
    _cov.ready = true;
    const spinner = document.getElementById('covSpinner');
    spinner.classList.add('show');
    try {
        _cov.data = await fetch('/api/analytics/coverage').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('covArea').style.display = '';
    renderCovTiles();
    renderCovMatrix();
    renderCovTable();
    const grid = document.getElementById('covMatrix');
    grid.addEventListener('mousemove', e => {
        const td = e.target.closest('td[data-cov]');
        const tip = document.getElementById('covTip');
        if (!td) { tip.style.display = 'none'; return; }
        tip.innerHTML = covTipHtml(covCell(td.dataset.cov));
        tip.style.display = 'block';
        const box = grid.getBoundingClientRect();
        const x = e.clientX - box.left + grid.scrollLeft, w = tip.offsetWidth;
        tip.style.left = `${Math.min(x + 14, grid.scrollWidth - w - 4)}px`;
        tip.style.top = `${e.clientY - box.top + 14}px`;
    });
    grid.addEventListener('mouseleave', () => { document.getElementById('covTip').style.display = 'none'; });
    touchPreview(grid, t => (t.closest && t.closest('td[data-cov]') ? t.closest('td[data-cov]').dataset.cov : null), null,
        () => { document.getElementById('covTip').style.display = 'none'; });
    grid.addEventListener('click', e => {
        const td = e.target.closest('td[data-cov]');
        if (!td) return;
        _cov.sel = td.dataset.cov;
        renderCovMatrix();
        renderCovTable();
        const row = document.querySelector(`#covTable tr[data-cov="${_cov.sel}"]`);
        if (row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    document.getElementById('covTable').addEventListener('click', e => {
        const a = e.target.closest('[data-cov-open]');
        if (!a) return;
        e.preventDefault();
        const [g, y] = a.dataset.covOpen.split(':');
        izlNavigateTo(COV_OPEN[g](+y), +y);
    });
}

const covKey = c => `${c.group}:${c.year}`;
const covCell = k => _cov.data.cells.find(c => covKey(c) === k);
const covGroupLabel = g => (_cov.data.groups.find(x => x.key === g) || {}).label || g;
const covN = n => (n || 0).toLocaleString('hr-HR');

function covTipHtml(c) {
    const lv = COV_LEVELS[c.level] || { label: 'nema rezultata' };
    const [, cand] = COV_CANDIDATES[c.candidates_known];
    return `<b>${escapeHtml(covGroupLabel(c.group))} ${c.year}.</b><br>
        Rezultati: ${lv.label}${c.stations ? ` (${covN(c.stations)} mjesta)` : ''}<br>
        Liste: ${covN(c.lists)} · ${cand}${c.candidates ? ` (${covN(c.candidates)})` : ''}${c.holders ? ` · ${covN(c.holders)} nositelja` : ''}<br>
        Izabrani: ${c.elected ? COV_ELECTED[c.elected.source] + (c.elected.n ? ` (${covN(c.elected.n)})` : '') : 'nisu u bazi'}
        ${c.nominators != null ? `<br>Predlagatelji: ${Math.round(c.nominators * 100)} % kandidata` : ''}
        ${c.note ? `<div class="text-muted mt-1">${escapeHtml(c.note)}</div>` : ''}`;
}

function renderCovTiles() {
    const cells = _cov.data.cells;
    const elections = cells.length;
    const station = cells.filter(c => c.level === 'station').length;
    const allCands = cells.filter(c => c.candidates_known === 'all').length;
    const years = new Set(cells.map(c => c.year));
    const tile = (title, big, sub) => `<div class="col-sm-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-3 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    document.getElementById('covTiles').innerHTML =
        tile('Izbora u bazi', elections, `${years.size} izbornih godina, ${Math.min(...years)}.–${Math.max(...years)}.`)
        + tile('Po biračkim mjestima', station, `od ${elections}; ostali samo kao zbroj`)
        + tile('Svi kandidati poznati', allCands, 'izbora na kojima su objavljeni svi kandidati')
        + tile('Predlagatelji', '2009.–2025.', 'za svakog kandidata za načelnika, gradonačelnika i župana');
}

function renderCovMatrix() {
    const cells = _cov.data.cells;
    const years = [...new Set(cells.map(c => c.year))].sort((a, b) => a - b);
    const at = {};
    cells.forEach(c => { at[covKey(c)] = c; });
    const head = `<tr><th></th>${years.map(y => `<th class="cov-year">${String(y).slice(2)}</th>`).join('')}</tr>`;
    const rows = _cov.data.groups.map(g => `<tr><th class="cov-group">${escapeHtml(g.label)}</th>${years.map(y => {
        const c = at[`${g.key}:${y}`];
        if (!c) return '<td class="cov-empty"></td>';
        const lv = COV_LEVELS[c.level] || { color: '#eee' };
        const dark = c.level === 'station' || c.level === 'municipality';
        return `<td data-cov="${covKey(c)}" class="cov-cell${_cov.sel === covKey(c) ? ' sel' : ''}"><span style="background:${lv.color};color:${dark ? '#fff' : '#1f3d6b'}">${COV_CANDIDATES[c.candidates_known][0]}</span></td>`;
    }).join('')}</tr>`).join('');
    document.getElementById('covMatrix').innerHTML = `<table class="cov-matrix">${head}${rows}</table><div class="cov-tip" id="covTip"></div>`;
    const seen = [...new Set(cells.map(c => c.level))];
    document.getElementById('covLegend').innerHTML =
        ['station', 'municipality', 'county', 'national'].filter(k => seen.includes(k) || (k === 'county' && seen.includes('unit')))
            .map(k => `<span class="me-3"><span class="cov-swatch" style="background:${COV_LEVELS[k].color}"></span>${k === 'county' ? 'županija / izborna jedinica' : COV_LEVELS[k].label}</span>`).join('')
        + Object.values(COV_CANDIDATES).filter(([m]) => m).map(([m, t]) => `<span class="me-3"><b>${m}</b> ${t}</span>`).join('');
}

function renderCovTable() {
    const byGroup = {};
    _cov.data.cells.forEach(c => (byGroup[c.group] = byGroup[c.group] || []).push(c));
    document.getElementById('covTable').innerHTML = _cov.data.groups.filter(g => byGroup[g.key]).map(g => {
        const rows = byGroup[g.key].sort((a, b) => a.year - b.year).map(c => {
            const lv = COV_LEVELS[c.level] || { label: '–', color: '#eee' };
            const open = COV_OPEN[c.group] && COV_OPEN[c.group](c.year);
            const [mark, cand] = COV_CANDIDATES[c.candidates_known];
            return `<tr data-cov="${covKey(c)}" class="${_cov.sel === covKey(c) ? 'table-active' : ''}">
                <td class="text-nowrap">${open ? `<a href="#" data-cov-open="${covKey(c)}" title="Otvori rezultate">${c.year}.</a>` : `${c.year}.`}</td>
                <td class="text-nowrap"><span class="cov-swatch" style="background:${lv.color}"></span>${lv.label}</td>
                <td class="text-end">${c.stations ? covN(c.stations) : '–'}</td>
                <td class="text-end">${covN(c.lists)}</td>
                <td class="text-nowrap">${mark ? `<b>${mark}</b> ` : ''}${cand}${c.candidates ? ` <span class="text-muted">(${covN(c.candidates)})</span>` : ''}${c.holders ? ` <span class="text-muted">(${covN(c.holders)})</span>` : ''}
                    ${c.nominators != null ? `<br><small class="text-muted">predlagatelji: ${Math.round(c.nominators * 100)} %</small>` : ''}</td>
                <td class="text-nowrap">${c.elected ? COV_ELECTED[c.elected.source] + (c.elected.n ? ` <span class="text-muted">(${covN(c.elected.n)})</span>` : '') : '<span class="text-muted">–</span>'}</td>
                <td>${c.turnout ? '<i class="bi bi-check-lg text-success" title="Izlaznost je u bazi"></i>' : '<span class="text-muted">–</span>'}</td>
                <td class="small text-muted">${c.note ? escapeHtml(c.note) : ''}</td></tr>`;
        }).join('');
        return `<tr class="cov-section"><th colspan="8">${escapeHtml(g.label)}</th></tr>${rows}`;
    }).join('');
}
