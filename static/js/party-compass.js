// Stranački kompas: party profiles, positions and the questionnaire.
// Part of the site script, split from templates/index.html; the files load
// in the order index.html lists them and share one global scope.
// Data: /api/stranacki-kompas (webapp/party_compass.py). The answers live only
// in `_kompas.answers`: they are never sent or stored.

const _kompas = { data: null, answers: {}, important: new Set(), shown: false, open: null };
const KOMPAS_SCALE = [[-2, 'Uopće se ne slažem'], [-1, 'Ne slažem se'], [0, 'Neutralno'], [1, 'Slažem se'], [2, 'U potpunosti se slažem']];
const KOMPAS_MIN_ANSWERS = 8;        // fewer answers rank parties by chance
const KOMPAS_MIN_SHARE = 0.5;        // a party is ranked if it has a position on this share of the answers

async function initKompas() {
    if (_kompas.data) return;
    const spinner = document.getElementById('kpSpinner');
    try {
        const r = await fetch('/api/stranacki-kompas');
        if (!r.ok) throw new Error(r.status);
        _kompas.data = await r.json();
    } catch (e) {
        spinner.innerHTML = '<div class="text-danger">Podaci se nisu učitali. Osvježi stranicu.</div>';
        return;
    }
    _kompas.colors = colorsForParties(_kompas.data.parties.map(p => p.name));
    spinner.style.display = 'none';
    kompasQuestions();
    kompasBar();
    kompasProfiles();
    kompasTable();
    kompasMethod();
}

// A quoted source as a link, with its page.
function kompasCite(source, page) {
    const s = _kompas.data.sources[source];
    if (!s) return '';
    return `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener">${escapeHtml(s.title)}</a>${page ? `, str. ${page}` : ''}`;
}

function kompasStance(v) {
    if (v >= 1.2) return 'u potpunosti za';
    if (v >= 0.4) return 'uglavnom za';
    if (v > -0.4) return 'u sredini';
    if (v > -1.2) return 'uglavnom protiv';
    return 'u potpunosti protiv';
}

// ---- Questionnaire ----
function kompasQuestions() {
    let topic = null, n = 0;
    document.getElementById('kpQuestions').innerHTML = _kompas.data.questions.map(q => {
        const head = q.topic !== topic ? `<h6 class="fw-bold mt-3 mb-2">${escapeHtml(q.topic)}</h6>` : '';
        topic = q.topic;
        n += 1;
        return `${head}<div class="card p-3 mb-2 kp-q">
            <div class="mb-2"><span class="text-muted me-1">${n}.</span>${escapeHtml(q.text)}</div>
            <div class="kp-scale" role="group" aria-label="${escapeHtml(q.text)}">
                ${KOMPAS_SCALE.map(([v, label]) => `<button type="button" class="btn btn-sm btn-outline-secondary" data-kp-q="${q.key}" data-kp-v="${v}" aria-pressed="false">${label}</button>`).join('')}
            </div>
            <label class="small text-muted mt-2"><input type="checkbox" class="form-check-input me-1" data-kp-important="${q.key}">Važno mi je (računa se dvostruko)</label>
        </div>`;
    }).join('');
}

function kompasBar() {
    const total = _kompas.data.questions.length, done = Object.keys(_kompas.answers).length;
    const left = KOMPAS_MIN_ANSWERS - done;
    document.getElementById('kpBar').innerHTML = `<div class="d-flex flex-wrap align-items-center gap-2">
        <button type="button" class="btn btn-sm btn-primary" id="kpShow"${left > 0 ? ' disabled' : ''}>Prikaži rezultat</button>
        <button type="button" class="btn btn-sm btn-outline-secondary" id="kpReset"${done ? '' : ' disabled'}>Počni ispočetka</button>
        <span class="small text-muted">Odgovoreno ${done} od ${total}. ${left > 0 ? `Za rezultat treba barem ${KOMPAS_MIN_ANSWERS} odgovora.` : 'Tvrdnje bez odgovora se ne računaju.'}</span>
    </div>`;
}

// Agreement in percent: 100 = same answers, 0 = opposite ends on everything.
// Only statements the reader answered and the party has a position on count.
function kompasScores() {
    const answered = _kompas.data.questions.filter(q => q.key in _kompas.answers);
    return _kompas.data.parties.map(p => {
        let gap = 0, weight = 0, compared = 0;
        answered.forEach(q => {
            const pos = q.positions[p.key];
            if (!pos) return;
            const w = _kompas.important.has(q.key) ? 2 : 1;
            gap += w * Math.abs(_kompas.answers[q.key] - pos.value) / 4;
            weight += w;
            compared += 1;
        });
        return { party: p, compared, answered: answered.length, match: weight ? 100 * (1 - gap / weight) : null,
                 ranked: compared > 0 && compared / answered.length >= KOMPAS_MIN_SHARE };
    }).sort((a, b) => (b.match ?? -1) - (a.match ?? -1));
}

function kompasRow(s) {
    const p = s.party, pct = Math.round(s.match), open = _kompas.open === p.key;
    return `<div class="kp-item">
        <button type="button" class="kp-row" data-kp-party="${p.key}" aria-expanded="${open}">
            <span class="kp-name fw-semibold">${escapeHtml(p.name)}</span>
            <span class="kp-track"><span style="width:${pct}%;background:${_kompas.colors[p.name]}"></span></span>
            <span class="kp-pct fw-semibold">${pct} %</span>
            <i class="bi bi-chevron-${open ? 'up' : 'down'}"></i>
            <span class="kp-count text-muted">uspoređeno ${s.compared} od ${s.answered} tvrdnji</span>
        </button>${open ? kompasWhy(p) : ''}</div>`;
}

// Statement by statement, the closest first.
function kompasWhy(p) {
    const rows = _kompas.data.questions.filter(q => q.key in _kompas.answers).map(q => {
        const pos = q.positions[p.key];
        return { q, pos, gap: pos ? Math.abs(_kompas.answers[q.key] - pos.value) : 9 };
    }).sort((a, b) => a.gap - b.gap);
    const mine = k => KOMPAS_SCALE.find(x => x[0] === _kompas.answers[k])[1].toLowerCase();
    return `<div class="kp-details">
        <p class="small mb-2">${escapeHtml(p.idea)}</p>
        ${rows.map(r => `<div class="kp-why">
            <div><i class="bi ${!r.pos ? 'bi-question-circle text-muted' : r.gap <= 1 ? 'bi-check-circle-fill kp-near' : r.gap < 2 ? 'bi-dash-circle text-muted' : 'bi-x-circle-fill kp-far'}"></i>
                <span class="fw-semibold">${escapeHtml(r.q.short)}</span>${_kompas.important.has(r.q.key) ? ' <span class="badge text-bg-light">važno</span>' : ''}</div>
            <div class="small text-muted">Ti: ${mine(r.q.key)}. ${escapeHtml(p.name)}: ${r.pos ? kompasStance(r.pos.value) : 'nema poznatog stava, ne računa se'}.</div>
            ${r.pos ? kompasEvidence(r.pos) : ''}
        </div>`).join('')}
    </div>`;
}

function kompasEvidence(pos) {
    const quote = pos.quote ? `„${escapeHtml(pos.quote)}” (${kompasCite(pos.source, pos.page)})` : '';
    const basis = pos.basis === 'ches' ? 'Procjena stručnjaka, CHES 2024.' : 'Naše čitanje izvora:';
    return `<div class="small">${basis} ${quote}</div>`;
}

function kompasResult() {
    const box = document.getElementById('kpResult');
    if (!_kompas.shown || Object.keys(_kompas.answers).length < KOMPAS_MIN_ANSWERS) { box.innerHTML = ''; return; }
    const scores = kompasScores();
    const ranked = scores.filter(s => s.ranked), few = scores.filter(s => !s.ranked);
    const values = Object.values(_kompas.answers);
    const flat = values.every(v => v === values[0]);
    const tie = ranked.length > 1 && ranked[0].match - ranked[1].match < 3;
    const names = ranked.filter(s => ranked[0].match - s.match < 3).map(s => escapeHtml(s.party.name));
    box.innerHTML = `<div class="card p-3 mb-3">
        <h6 class="fw-bold mb-1">${tie ? `Najbliže su ti: ${names.slice(0, -1).join(', ')} i ${names[names.length - 1]}` : `Najbliža ti je stranka: ${names[0]}`}</h6>
        <p class="small text-muted mb-2">${tie ? 'Razlika među njima manja je od 3 postotna boda, pa poredak među njima ne znači mnogo. ' : ''}${flat ? 'Svi su tvoji odgovori jednaki, pa rezultat ne govori mnogo. ' : ''}Klikni stranku za razloge. Ovo je usporedba stavova, a ne preporuka za koga glasati.</p>
        ${ranked.map(kompasRow).join('')}
    </div>
    ${few.length ? `<div class="card p-3 mb-3" id="kpFew">
        <h6 class="fw-bold mb-1">Stranke s premalo poznatih stavova</h6>
        <p class="small text-muted mb-2">Imaju stav o manje od ${Math.round(KOMPAS_MIN_SHARE * 100)} % tvojih odgovora, pa njihov postotak nije usporediv s onima gore.</p>
        ${few.map(s => s.compared ? kompasRow(s) : `<div class="small py-1">${escapeHtml(s.party.name)}: nema stava ni o jednoj od ovih tvrdnji.</div>`).join('')}
    </div>` : ''}`;
}

// ---- Profiles ----
// Where the experts put the parties: economy left to right, society bottom to top.
function kompasMap() {
    const W = 420, H = 360, L = 34, T = 14, w = W - L - 14, h = H - T - 34;
    const x = v => L + v / 10 * w, y = v => T + (1 - v / 10) * h;
    const dots = _kompas.data.parties.filter(p => p.lrecon !== null).map(p =>
        `<g><title>${escapeHtml(p.name)}: gospodarstvo ${hrNum(p.lrecon)}, društvo ${hrNum(p.galtan)}</title>
            <circle cx="${x(p.lrecon)}" cy="${y(p.galtan)}" r="7" fill="${_kompas.colors[p.name]}" stroke="#fff" stroke-width="1.5"/>
            <text x="${x(p.lrecon) + 11}" y="${y(p.galtan) + 4}" font-size="13" font-weight="600" fill="#212529">${escapeHtml(p.name)}</text></g>`).join('');
    return `<div class="card p-3 mb-3"><h6 class="fw-bold mb-1">Ideološka karta</h6>
        <p class="small text-muted mb-2">Položaj osam stranaka prema procjeni politologa (${kompasCite('ches')}), na ljestvicama od 0 do 10. Za ostale stranke takve procjene nema.</p>
        <svg class="kp-map" viewBox="0 0 ${W} ${H}" role="img" aria-label="Stranke prema gospodarstvu i društvenim pitanjima">
            <rect x="${L}" y="${T}" width="${w}" height="${h}" fill="#f8f9fa" stroke="#dee2e6"/>
            <path d="M${x(5)} ${T}v${h}M${L} ${y(5)}h${w}" stroke="#ced4da" stroke-dasharray="4 4"/>
            ${dots}
            <text x="${L}" y="${H - 12}" font-size="12" fill="#6c757d">Gospodarstvo: lijevo</text>
            <text x="${W - 14}" y="${H - 12}" font-size="12" fill="#6c757d" text-anchor="end">desno</text>
            <text transform="translate(22 ${T + h}) rotate(-90)" font-size="12" fill="#6c757d">Društvo: liberalno</text>
            <text transform="translate(22 ${T}) rotate(-90)" font-size="12" fill="#6c757d" text-anchor="end">tradicionalno</text>
        </svg></div>`;
}

function hrNum(v) { return v.toFixed(1).replace('.', ','); }

function kompasProfiles() {
    document.getElementById('kpParties').innerHTML = kompasMap() + `<div class="row g-3 mb-3">${_kompas.data.parties.map(p => `
        <div class="col-lg-6"><div class="card p-3 h-100" style="border-left:5px solid ${_kompas.colors[p.name]}">
            <h6 class="fw-bold mb-0">${escapeHtml(p.name)}</h6>
            ${p.full !== p.name ? `<div class="small text-muted">${escapeHtml(p.full)}</div>` : ''}
            <p class="mt-2 mb-2">${escapeHtml(p.idea)}</p>
            <div class="small mb-2">Svojim riječima: „${escapeHtml(p.self.text)}” (${kompasCite(p.self.source, p.self.page)})</div>
            <ul class="small mb-2 ps-3">${p.points.map(x => `<li>${escapeHtml(x.text)} <span class="text-muted">(${kompasCite(x.source, x.page)})</span></li>`).join('')}</ul>
            ${p.note ? `<div class="small text-muted mb-2"><i class="bi bi-info-circle"></i> ${escapeHtml(p.note)}</div>` : ''}
            <a class="small mt-auto" href="/stranke/${p.registry}">Izborni rezultati stranke <i class="bi bi-arrow-right"></i></a>
        </div></div>`).join('')}</div>`;
}

// ---- All positions in one table ----
function kompasTable() {
    const { parties, questions } = _kompas.data;
    // Teal for, orange against (as the swing map): blue and red would read as HDZ and SDP.
    const cell = pos => {
        if (!pos) return '<td class="text-muted" title="Nema poznatog stava">·</td>';
        const v = pos.value, a = Math.min(1, Math.abs(v) / 2) * 0.75;
        const rgb = v >= 0 ? '0,121,107' : '179,88,6';
        const sign = v >= 1.2 ? '++' : v >= 0.4 ? '+' : v > -0.4 ? '0' : v > -1.2 ? '−' : '−−';
        return `<td style="background:rgba(${rgb},${a.toFixed(2)})" title="${kompasStance(v)}${pos.basis === 'ches' ? ' (CHES 2024.)' : ' (izvor stranke ili izjava)'}${pos.quote ? `: ${escapeHtml(pos.quote)}` : ''}">${sign}${pos.basis === 'ches' ? '' : '*'}</td>`;
    };
    document.getElementById('kpTable').innerHTML = `<div class="card p-3 mb-3">
        <p class="small text-muted mb-2"><b>++</b> u potpunosti za, <b>+</b> uglavnom za, <b>0</b> u sredini, <b>−</b> uglavnom protiv, <b>−−</b> u potpunosti protiv, <b>·</b> nema poznatog stava. Zvjezdica: naše čitanje izvora stranke ili izjave; bez nje: procjena stručnjaka. Za citat zadrži pokazivač na polju.</p>
        <div class="table-responsive"><table class="table table-sm kp-matrix mb-0">
            <thead><tr><th>Tvrdnja</th>${parties.map(p => `<th>${escapeHtml(p.name)}</th>`).join('')}</tr></thead>
            <tbody>${questions.map(q => `<tr><th title="${escapeHtml(q.text)}">${escapeHtml(q.short)}</th>${parties.map(p => cell(q.positions[p.key])).join('')}</tr>`).join('')}</tbody>
        </table></div></div>`;
}

function kompasMethod() {
    const [y, m, d] = _kompas.data.checked.split('-').map(Number);
    document.getElementById('kpMethod').innerHTML = `<b>Kako se računa.</b> Svaki odgovor i svaki stav stranke broj je od −2 do 2. Slaganje je 100 % kad su odgovori isti, a 0 % kad su posvuda na suprotnim krajevima. Za osam stranaka (HDZ, SDP, Možemo!, Most, DP, Centar, IDS, SDSS) stavovi dolaze iz ankete ${kompasCite('ches')}, u kojoj politolozi ocjenjuju stranke. Tvrdnje smo mi sastavili prema njezinim ljestvicama, pa nisu doslovna pitanja iz ankete. Ona opisuje 2024. godinu. Ostale stranke i tvrdnje o zdravstvu, stanovanju, pobačaju i vojnom roku ocijenjene su prema programima i izjavama: 2 znači jasno izrečen stav, 1 djelomičan ili s ogradom. Gdje stava nema, stranka se za tu tvrdnju ne računa. Izvori su pročitani ${d}. ${m}. ${y}.`;
}

document.getElementById('module-now-compass').addEventListener('click', e => {
    const tab = e.target.closest('[data-kp-tab]');
    if (tab) {
        document.querySelectorAll('[data-kp-tab]').forEach(b => {
            b.classList.toggle('btn-primary', b === tab);
            b.classList.toggle('btn-outline-primary', b !== tab);
        });
        [['quiz', 'kpQuiz'], ['parties', 'kpParties'], ['table', 'kpTable']].forEach(([k, id]) => {
            document.getElementById(id).style.display = k === tab.dataset.kpTab ? '' : 'none';
        });
        return;
    }
    const answer = e.target.closest('[data-kp-v]');
    if (answer) {
        const key = answer.dataset.kpQ, v = +answer.dataset.kpV;
        if (_kompas.answers[key] === v) delete _kompas.answers[key];        // a second click takes the answer back
        else _kompas.answers[key] = v;
        document.querySelectorAll(`[data-kp-q="${key}"]`).forEach(b => {
            const on = _kompas.answers[key] === +b.dataset.kpV;
            b.setAttribute('aria-pressed', on);
            b.classList.toggle('btn-secondary', on);
            b.classList.toggle('btn-outline-secondary', !on);
        });
        kompasBar();
        kompasResult();
        return;
    }
    if (e.target.closest('#kpShow')) {
        _kompas.shown = true;
        kompasResult();
        document.getElementById('kpResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
        return;
    }
    if (e.target.closest('#kpReset')) {
        Object.assign(_kompas, { answers: {}, important: new Set(), shown: false, open: null });
        kompasQuestions();
        kompasBar();
        kompasResult();
        document.getElementById('module-now-compass').scrollIntoView({ block: 'start' });
        return;
    }
    const row = e.target.closest('[data-kp-party]');
    if (row) {
        _kompas.open = _kompas.open === row.dataset.kpParty ? null : row.dataset.kpParty;
        kompasResult();
    }
});
document.getElementById('module-now-compass').addEventListener('change', e => {
    const key = e.target.dataset.kpImportant;
    if (!key) return;
    if (e.target.checked) _kompas.important.add(key); else _kompas.important.delete(key);
    kompasResult();
});
