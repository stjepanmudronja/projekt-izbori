// Aktualno: Politička situacija and Sabor danas (webapp/sabor_now.py:
// /api/politicka-situacija, /api/sabor-danas). Not election results: the
// roster is read weekly from sabor.hr (sync_sabor), the majority is curated.
// Part of the site script; the files share one global scope.

const SN_VOTE_COLORS = { za: '#1f7a4d', protiv: '#c62828', suzdrzan: '#b0b7c3' };
const SN_VOTE_LABELS = { za: 'Za Vladu', protiv: 'Protiv', suzdrzan: 'Suzdržan / ne glasuje' };
const SN_BLOC_LABELS = { vecina: 'Vladajuća većina', oporba: 'Oporba', neodredeno: 'Neodređeno' };
const SN_STATUS_LABELS = { aktivan: 'Aktivan', mirovanje: 'U mirovanju', zavrsen: 'Završen' };
const _sit = { ready: false, data: null, votes: {}, open: new Set(), scenario: 'sada' };
const _sd = { ready: false, data: null, club: null };

const snDate = iso => {
    if (!iso) return '–';
    const d = new Date(iso.length === 10 ? iso + 'T12:00:00' : iso);
    return d.toLocaleDateString('hr-HR', { day: 'numeric', month: 'numeric', year: 'numeric' });
};
const snDateTime = iso => (iso ? new Date(iso).toLocaleString('hr-HR', { day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '–');
// 'Klub zastupnika Mosta' -> 'Mosta' reads as the club; 'Klub zastupnika nacionalnih manjina' keeps 'Klub'.
const snShortClub = c => {
    const t = (c || 'Bez kluba').replace(/^Klub zastupnika /, '');
    return /^[a-zčćšđž]/.test(t) ? 'Klub ' + t : t.replace(/^Klub /, 'Klub ');
};
const snPerson = m => (m.person_id ? personLinkHtml(m.name, m.person_id) : escapeHtml(m.name));
const snSaborLink = m => `<a href="${m.url}" target="_blank" rel="noopener" class="text-muted ms-1" title="Stranica zastupnika na sabor.hr"><i class="bi bi-box-arrow-up-right"></i></a>`;

// Empty seats: first the dormant mandates nobody holds (Dizdar's), then any other.
function snEmptySeats(n, unfilled) {
    return Array.from({ length: Math.max(n, 0) }, (_, i) => {
        const u = (unfilled || [])[i];
        return { color: '#ffffff', stroke: '#b0b7c3', title: u ? `Mandat: ${u.name} (${u.party_abbr || 'nezavisni'}), u mirovanju ${u.note}` : 'Prazno mjesto (zastupnik još nije preuzeo mandat)' };
    });
}
function snVacantText(n, unfilled) {
    if (n <= 0) return '';
    const named = (unfilled || []).slice(0, n).map(u => u.name.split(' ').pop());
    if (n === 1 && named.length === 1) return `1 mandat u mirovanju bez zamjenika (${named[0]})`;
    return `${n} ${n === 1 ? 'mjesto prazno' : 'mjesta prazna'}${named.length ? ` (${named.join(', ')})` : ''}`;
}
// Where the substitute goes: the name, or the curated explanation of why there is none.
function snSubstituteHtml(m, active) {
    if (m.substitute) {
        const s = active.find(a => a.name === m.substitute);
        return s ? snPerson(s) : escapeHtml(m.substitute);
    }
    const n = m.mandate_note;
    if (!n) return '<span class="text-muted">–</span>';
    return `<b>${escapeHtml(n.short)}</b><div class="small text-muted">${escapeHtml(n.text)}</div>`
        + `<div class="small">${n.sources.map(([l, u]) => `<a href="${u}" target="_blank" rel="noopener">${escapeHtml(l)} <i class="bi bi-box-arrow-up-right"></i></a>`).join(' · ')}</div>`;
}

// A hemicycle of `seats` [{color, title}] in the given order, left to right.
function snHemicycle(el, seats) {
    const n = seats.length, rows = 8, r0 = 0.38, r1 = 1;
    const radii = Array.from({ length: rows }, (_, i) => r0 + (r1 - r0) * i / (rows - 1));
    const total = radii.reduce((a, b) => a + b, 0);
    let counts = radii.map(r => Math.round(n * r / total));
    counts[rows - 1] += n - counts.reduce((a, b) => a + b, 0);
    const pts = [];
    radii.forEach((r, i) => {
        const k = counts[i];
        for (let j = 0; j < k; j++) {
            const a = Math.PI * (k === 1 ? 0.5 : j / (k - 1));
            pts.push({ a, x: -Math.cos(a) * r, y: Math.sin(a) * r });
        }
    });
    pts.sort((p, q) => p.a - q.a || q.y - p.y);
    const W = 600, H = 320, s = 280, cx = W / 2, cy = H - 14, rad = 9.5;
    const dots = pts.map((p, i) => {
        const st = seats[i];
        return `<circle cx="${(cx + p.x * s).toFixed(1)}" cy="${(cy - p.y * s).toFixed(1)}" r="${rad}" fill="${st.color}"${st.stroke ? ` stroke="${st.stroke}" stroke-width="2.5"` : ''}${st.key ? ` data-sn-seat="${escapeHtml(st.key)}"` : ''} style="cursor:${st.key ? 'pointer' : 'default'}"><title>${escapeHtml(st.title)}</title></circle>`;
    }).join('');
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="sn-hemi" role="img" aria-label="Raspored mjesta u Saboru">${dots}</svg>`;
}

function snSyncNote(sync) {
    const failed = sync.failed ? ` <span class="text-danger">Zadnja provjera ${snDateTime(sync.failed.at)} nije uspjela.</span>` : '';
    return `Podaci sa <a href="${sync.source}" target="_blank" rel="noopener">sabor.hr</a>, provjereno ${snDateTime(sync.last)}; provjerava se jednom tjedno.${failed}`;
}

// ---------------------------------------------------------------- Politička situacija

async function initSituation() {
    if (_sit.ready) return;
    _sit.ready = true;
    const spinner = document.getElementById('psSpinner');
    spinner.classList.add('show');
    try {
        _sit.data = await fetch('/api/politicka-situacija').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('psArea').style.display = '';
    const d = _sit.data;
    document.getElementById('psScenarios').innerHTML = d.scenarios.map(s =>
        `<button type="button" class="btn btn-sm btn-outline-primary" data-ps-scenario="${s.key}">${escapeHtml(s.label)}</button>`).join('');
    document.getElementById('psScenarios').addEventListener('click', e => {
        const b = e.target.closest('[data-ps-scenario]');
        if (b) psApplyScenario(b.dataset.psScenario);
    });
    document.getElementById('psClubs').addEventListener('click', e => {
        const v = e.target.closest('[data-ps-club-vote]');
        if (v) {
            const [club, vote] = [v.dataset.psClub, v.dataset.psClubVote];
            d.members.filter(m => m.club === club).forEach(m => { _sit.votes[m.slug] = vote; });
            psMarkCustom();
            return renderSituation();
        }
        const mv = e.target.closest('[data-ps-member-vote]');
        if (mv) {
            _sit.votes[mv.dataset.psSlug] = mv.dataset.psMemberVote;
            psMarkCustom();
            return renderSituation();
        }
        const t = e.target.closest('[data-ps-toggle]');
        if (t) {
            const c = t.dataset.psToggle;
            _sit.open.has(c) ? _sit.open.delete(c) : _sit.open.add(c);
            renderSituation();
        }
    });
    document.getElementById('psHemi').addEventListener('click', e => {
        const c = e.target.closest('[data-sn-seat]');
        if (!c) return;
        const m = d.members.find(x => x.slug === c.dataset.snSeat);
        if (!m) return;
        const order = ['za', 'suzdrzan', 'protiv'];
        _sit.votes[m.slug] = order[(order.indexOf(_sit.votes[m.slug]) + 1) % 3];
        psMarkCustom();
        renderSituation();
    });
    const ev = d.events.map(e => `<div class="ps-event">
        <div class="small text-muted">${snDate(e.date)}</div>
        <div class="fw-semibold">${escapeHtml(e.title)}</div>
        <div class="small">${escapeHtml(e.text)}</div>
        <div class="small"><a href="${e.url}" target="_blank" rel="noopener">${escapeHtml(e.source)} <i class="bi bi-box-arrow-up-right"></i></a></div></div>`).join('');
    document.getElementById('psEvents').innerHTML = ev;
    document.getElementById('psMethod').innerHTML =
        `<b>Kako se čita.</b> Sastav Sabora i klubovi zastupnika: ${snSyncNote(d.sync)} Tko pripada vladajućoj većini nije objavljen kao podatak; procjena je stanje na dan ${snDate(d.as_of)}, iz klubova zastupnika, glasovanja o proračunu i vijesti navedenih gore. `
        + `${escapeHtml(d.basis)} `
        + `Za povjerenje Vladi, nepovjerenje i proračun potrebna je većina svih zastupnika (${d.majority} od ${d.seats}), bez obzira na to koliko ih je prisutno; prijedlog nepovjerenja mora potpisati najmanje ${d.no_confidence_proposers} zastupnik. Mandat u mirovanju bez zamjenika i dalje se broji u 151 (Ustavni sud, ožujak 2025.), pa granica ostaje ${d.majority}. Zastupnici nemaju obvezujući mandat: odluka stranke ne obvezuje njezine zastupnike.`;
    psApplyScenario('sada');
}

function psDefaultVote(m) { return m.bloc === 'vecina' ? 'za' : m.bloc === 'oporba' ? 'protiv' : 'suzdrzan'; }

function psApplyScenario(key) {
    const d = _sit.data;
    const sc = d.scenarios.find(s => s.key === key) || d.scenarios[0];
    _sit.scenario = sc.key;
    d.members.forEach(m => { _sit.votes[m.slug] = psDefaultVote(m); });
    Object.entries(sc.set).forEach(([k, vote]) => {
        if (k.startsWith('club:')) d.members.filter(m => m.club === k.slice(5)).forEach(m => { _sit.votes[m.slug] = vote; });
        else _sit.votes[k] = vote;
    });
    renderSituation();
}

function psMarkCustom() { _sit.scenario = null; }

const PS_CLUB_ORDER = ['vecina', 'neodredeno', 'oporba'];

function renderSituation() {
    const d = _sit.data;
    document.querySelectorAll('#psScenarios button').forEach(b => b.classList.toggle('active', b.dataset.psScenario === _sit.scenario));
    const tally = { za: 0, protiv: 0, suzdrzan: 0 };
    d.members.forEach(m => tally[_sit.votes[m.slug]]++);
    const vacant = d.seats - d.active;
    const hasMajority = tally.za >= d.majority;
    const falls = tally.protiv >= d.majority;
    // Seats: opposition left, undecided, majority right; within a bloc by club size.
    const clubSize = {};
    d.members.forEach(m => { clubSize[m.club] = (clubSize[m.club] || 0) + 1; });
    const voteRank = { protiv: 0, suzdrzan: 1, za: 2 };
    const ordered = [...d.members].sort((a, b) => voteRank[_sit.votes[a.slug]] - voteRank[_sit.votes[b.slug]]
        || (clubSize[b.club] - clubSize[a.club]) * (_sit.votes[a.slug] === 'za' ? -1 : 1)
        || a.club.localeCompare(b.club) || a.last_name.localeCompare(b.last_name));
    const seats = ordered.map(m => ({
        key: m.slug, color: SN_VOTE_COLORS[_sit.votes[m.slug]], stroke: m.key_note ? '#f2a900' : null,
        title: `${m.name} (${m.party_abbr || 'nezavisni'}), ${snShortClub(m.club)}: ${SN_VOTE_LABELS[_sit.votes[m.slug]]}${m.key_note ? ' · ' + m.key_note : ''}. Klikni za promjenu.`,
    }));
    const za = seats.filter(s => s.color === SN_VOTE_COLORS.za);
    const rest = seats.filter(s => s.color !== SN_VOTE_COLORS.za);
    const empty = snEmptySeats(vacant, d.unfilled);
    snHemicycle(document.getElementById('psHemi'), [...rest, ...empty, ...za]);

    const tile = (title, big, sub, cls) => `<div class="col-6 col-xl-3"><div class="card p-3 h-100 ${cls || ''}">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    const margin = tally.za - d.majority;
    document.getElementById('psTiles').innerHTML =
        tile('Za Vladu', tally.za, `potrebno ${d.majority} od ${d.seats}`, hasMajority ? 'ps-ok' : 'ps-bad')
        + tile('Protiv', tally.protiv, falls ? 'dovoljno za izglasavanje nepovjerenja' : `nepovjerenju treba ${d.majority - tally.protiv} više`)
        + tile('Suzdržani / ne glasuju', tally.suzdrzan, `${d.active} aktivnih zastupnika${vacant ? `; ${snVacantText(vacant, d.unfilled)}` : ''}`)
        + tile('Ishod', hasMajority ? 'Vlada ima većinu' : (falls ? 'Vlada pada' : 'Vlada bez većine'),
            hasMajority ? `${margin === 0 ? 'točno potrebna većina' : `${margin} ${margin === 1 ? 'glas' : 'glasa'} iznad granice`}`
                : falls ? `${tally.protiv} glasova za nepovjerenje` : `nedostaje ${-margin}; nepovjerenje ipak ne prolazi`, hasMajority ? 'ps-ok' : 'ps-bad');

    // Clubs, grouped by bloc.
    const clubs = {};
    d.members.forEach(m => { (clubs[m.club] = clubs[m.club] || { name: m.club, members: [], bloc: {} }).members.push(m); clubs[m.club].bloc[m.bloc] = 1; });
    const blocOf = c => PS_CLUB_ORDER.find(b => c.members.every(m => m.bloc === b)) || 'mjesovito';
    const groups = { vecina: [], neodredeno: [], mjesovito: [], oporba: [] };
    Object.values(clubs).sort((a, b) => b.members.length - a.members.length).forEach(c => groups[blocOf(c)].push(c));
    const groupTitle = { vecina: 'Vladajuća većina', neodredeno: 'Neodređeno', mjesovito: 'Klubovi s članovima u većini i oporbi', oporba: 'Oporba' };
    const btn = (vote, active, attrs) => `<button type="button" class="btn btn-sm ${active ? 'ps-vote-on' : 'btn-light'}" style="${active ? `background:${SN_VOTE_COLORS[vote]};color:#fff;` : ''}" ${attrs}>${vote === 'za' ? 'Za' : vote === 'protiv' ? 'Protiv' : 'Suzdržan'}</button>`;
    let html = '';
    Object.entries(groups).forEach(([g, cs]) => {
        if (!cs.length) return;
        // Count MPs, not clubs: a bloc's members can sit in a mixed club
        // (Štromar and Hodžić with HSS-HNS, Kajtazi in none), so the clubs
        // listed under "Vladajuća većina" hold fewer than the majority has.
        const here = cs.reduce((a, c) => a + c.members.length, 0);
        let count;
        if (g === 'mjesovito') {
            const split = PS_CLUB_ORDER.map(b => [b, cs.reduce((a, c) => a + c.members.filter(m => m.bloc === b).length, 0)]).filter(([, n]) => n);
            const word = { vecina: 'u većini', neodredeno: 'neodređeno', oporba: 'u oporbi' };
            count = `${here} zastupnika: ${split.map(([b, n]) => `${n} ${word[b]}`).join(', ')}`;
        } else {
            const all = d.members.filter(m => m.bloc === g).length;
            count = all === here ? `${all} zastupnika` : `${all} zastupnika, od toga ${here} u ovim klubovima i ${all - here} u mješovitim klubovima`;
        }
        html += `<div class="ps-group-title">${groupTitle[g]} <span class="text-muted text-none">· ${count}</span></div>`;
        cs.forEach(c => {
            const votes = new Set(c.members.map(m => _sit.votes[m.slug]));
            const one = votes.size === 1 ? [...votes][0] : null;
            const za = c.members.filter(m => _sit.votes[m.slug] === 'za').length;
            const key = c.members.some(m => m.key_note);
            const open = _sit.open.has(c.name);
            const attrs = v => `data-ps-club="${escapeHtml(c.name)}" data-ps-club-vote="${v}"`;
            html += `<div class="ps-club">
                <div class="d-flex flex-wrap align-items-center gap-2">
                    <button type="button" class="btn btn-sm btn-link p-0 text-start text-decoration-none flex-grow-1" data-ps-toggle="${escapeHtml(c.name)}">
                        <i class="bi bi-chevron-${open ? 'down' : 'right'} me-1"></i><b>${escapeHtml(snShortClub(c.name))}</b>
                        <span class="text-muted">· ${c.members.length} ${c.members.length === 1 ? 'zastupnik' : 'zastupnika'}${one ? '' : `, ${za} za`}</span>${c.members.some(m => m.left_list || m.switched) ? ` <span class="badge sn-moved" title="Neki su zastupnici ovog kluba izabrani na listi druge stranke ili su prije bili u drugom klubu"><i class="bi bi-arrow-left-right"></i> ${c.members.filter(m => m.left_list || m.switched).length}</span>` : ''}${key ? ' <i class="bi bi-star-fill text-warning" title="U klubu su zastupnici koji mogu odlučiti glasovanje"></i>' : ''}
                    </button>
                    <div class="btn-group" role="group">${['za', 'suzdrzan', 'protiv'].map(v => btn(v, one === v, attrs(v))).join('')}</div>
                </div>`;
            if (open) {
                html += '<div class="ps-members">' + c.members.map(m => `<div class="d-flex flex-wrap align-items-center gap-2 ps-member">
                    <div class="ps-member-name">${snPerson(m)} <span class="text-muted small">${escapeHtml(m.party_abbr || 'nezavisni')}</span>${snMovedBadge(m)}${m.key_note ? ` <span class="small ps-key"><i class="bi bi-star-fill"></i> ${escapeHtml(m.key_note)}</span>` : ''}${snMovedLine(m)}</div>
                    <div class="btn-group" role="group">${['za', 'suzdrzan', 'protiv'].map(v => btn(v, _sit.votes[m.slug] === v, `data-ps-slug="${m.slug}" data-ps-member-vote="${v}"`)).join('')}</div></div>`).join('') + '</div>';
            }
            html += '</div>';
        });
    });
    document.getElementById('psClubs').innerHTML = html;
}

// A change during the term: today's party is not on the list that elected
// the MP (sabor.hr keeps no party history, so this is all it shows), or the
// MP sat in another club before.
const snIndependent = m => (m.gender === 'F' ? 'nezavisna' : m.gender === 'M' ? 'nezavisan' : 'nezavisan/a');
const snWas = m => (m.gender === 'F' ? 'Izabrana' : m.gender === 'M' ? 'Izabran' : 'Izabran/a');
function snMovedBadge(m) {
    if (m.left_list === 'stranka') return ' <span class="badge sn-moved" title="Danas u stranci koje nema na listi na kojoj je izabran/a"><i class="bi bi-arrow-left-right"></i> nova stranka</span>';
    if (m.left_list === 'nezavisni') return ` <span class="badge sn-moved sn-moved-ind" title="Izabran/a na stranačkoj listi, danas nezavisan/a"><i class="bi bi-arrow-left-right"></i> sada ${snIndependent(m)}</span>`;
    if (m.switched) return ' <span class="badge sn-moved sn-moved-ind" title="Prije u drugom klubu"><i class="bi bi-arrow-left-right"></i> novi klub</span>';
    return '';
}
function snMovedLine(m) {
    if (!m.left_list && !m.switched) return '';
    const parts = [];
    if (m.left_list) parts.push(`${snWas(m)} na: ${escapeHtml(m.elected_list.replace(/^lista /, 'listi '))}; danas ${m.left_list === 'nezavisni' ? snIndependent(m) : `<b>${escapeHtml(m.party)}</b>`}.`);
    const prev = m.previous_clubs.filter(p => !m.clubs.includes(p));
    if (prev.length) parts.push(`Prije u klubu: ${prev.map(p => escapeHtml(snShortClub(p))).join('; ')}.`);
    return `<div class="small text-muted sn-moved-line">${parts.join(' ')}</div>`;
}

// ---------------------------------------------------------------- Sabor danas

async function initSaborToday() {
    if (_sd.ready) return;
    _sd.ready = true;
    const spinner = document.getElementById('sdSpinner');
    spinner.classList.add('show');
    try {
        _sd.data = await fetch('/api/sabor-danas').then(r => r.json());
    } finally {
        spinner.classList.remove('show');
    }
    document.getElementById('sdArea').style.display = '';
    document.getElementById('sdSearch').addEventListener('input', renderSdTable);
    document.getElementById('sdStatus').addEventListener('change', renderSdTable);
    document.getElementById('sdLegend').addEventListener('click', e => {
        const b = e.target.closest('[data-sd-club]');
        if (!b) return;
        _sd.club = _sd.club === b.dataset.sdClub ? null : b.dataset.sdClub;
        renderSaborToday();
        document.getElementById('sdTableCard').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    document.getElementById('sdHemi').addEventListener('click', e => {
        const c = e.target.closest('[data-sn-seat]');
        if (!c) return;
        const m = _sd.data.members.find(x => x.slug === c.dataset.snSeat);
        if (m) { _sd.club = m.club; renderSaborToday(); }
    });
    document.getElementById('sdMethod').innerHTML = `<b>Kako se čita.</b> ${snSyncNote(_sd.data.sync)} `
        + 'Zastupnici nacionalnih manjina često su članovi Kluba nacionalnih manjina i još jednog kluba; ovdje se broje u tom drugom. '
        + '„Prije u klubu” je popis prethodnih klubova sa stranice zastupnika na sabor.hr, bez datuma; klub koji se raspao (npr. IDS-ov) pojavljuje se i ondje. '
        + 'Promjene stranke ili kluba nakon prve provjere bilježe se s datumom provjere koja ih je prva vidjela, ne s datumom promjene.';
    renderSaborToday();
}

function sdClubParty(club, members) {
    // A club takes the colour of its largest party that has one.
    const c = {};
    members.filter(m => m.club === club).forEach(m => { c[m.party_abbr] = (c[m.party_abbr] || 0) + 1; });
    const top = Object.entries(c).sort((a, b) => b[1] - a[1]).map(([p]) => p);
    return top.find(p => partyColorKey(p)) || null;
}

function renderSaborToday() {
    const d = _sd.data;
    const active = d.members.filter(m => m.status === 'aktivan');
    const switched = active.filter(m => m.switched);
    const tile = (title, big, sub) => `<div class="col-6 col-xl-3"><div class="card p-3 h-100">
        <div class="small text-muted">${title}</div><div class="fs-4 fw-bold">${big}</div><div class="small">${sub}</div></div></div>`;
    const vacant = d.seats - active.length;
    document.getElementById('sdTiles').innerHTML =
        tile('Aktivni zastupnici', active.length, `od ${d.seats} mjesta${vacant ? `; ${snVacantText(vacant, d.unfilled)}` : ''}`)
        + tile('Mandat u mirovanju', d.counts.mirovanje || 0, 'ministri i drugi; mijenjaju ih zamjenici')
        + tile('Završen mandat', d.counts.zavrsen || 0, 'ostavke i drugo od 2024.')
        + tile('Promijenili klub', switched.length, 'aktivni zastupnici koji su prije bili u drugom klubu');

    // Hemicycle by club, biggest clubs to the edges? Simply by club size, party colours.
    const clubs = d.clubs;
    // Two clubs led by the same party: the smaller goes by its own name.
    const partyOf = {}, taken = new Set();
    clubs.forEach(c => {
        const p = sdClubParty(c.key, active);
        partyOf[c.key] = p && !taken.has(p) ? p : c.key || 'NEZAVISNI';
        taken.add(p);
    });
    const colors = colorsForParties(clubs.map(c => partyOf[c.key]));
    const colorOf = {};
    clubs.forEach(c => { colorOf[c.key] = colors[partyOf[c.key]]; });
    const seats = [];
    clubs.forEach(c => active.filter(m => m.club === c.key).forEach(m => seats.push({
        key: m.slug, color: colorOf[c.key], stroke: _sd.club != null && _sd.club === c.key ? '#111' : null,
        title: `${m.name} (${m.party_abbr || 'nezavisni'}), ${snShortClub(c.key)}`,
    })));
    seats.push(...snEmptySeats(vacant, d.unfilled));
    snHemicycle(document.getElementById('sdHemi'), seats);
    document.getElementById('sdLegend').innerHTML = clubs.map(c => `<button type="button" class="sd-legend-item${_sd.club === c.key ? ' active' : ''}" data-sd-club="${escapeHtml(c.key)}">
        <span class="sd-swatch" style="background:${colorOf[c.key]}"></span><span class="flex-grow-1 text-start">${escapeHtml(snShortClub(c.name))}
        <span class="text-muted small d-block">${c.parties.map(([p, n]) => `${escapeHtml(p)} ${n}`).join(', ')}</span></span><b>${c.count}</b></button>`).join('');

    // Club switches.
    document.getElementById('sdSwitchers').innerHTML = switched.length ? switched.map(m => `<tr>
        <td>${snPerson(m)}${snSaborLink(m)}</td>
        <td>${escapeHtml(snShortClub(m.club))}<div class="small text-muted">${escapeHtml(m.party || 'nezavisni')}</div></td>
        <td>${m.previous_clubs.map(c => `<div>${escapeHtml(snShortClub(c))}</div>`).join('')}</td>
        <td class="small text-muted">${escapeHtml(m.elected_list)}</td></tr>`).join('')
        : '<tr><td colspan="4" class="text-muted">Nitko.</td></tr>';

    // Change log.
    const labels = { status: 'Status mandata', party: 'Stranka', club: 'Klub', new: 'Novi zastupnik' };
    const val = (f, v) => (f === 'status' || f === 'new' ? SN_STATUS_LABELS[v] || v : snShortClub(v)) || '–';
    document.getElementById('sdChanges').innerHTML = d.changes.length ? d.changes.map(c => `<tr>
        <td class="text-nowrap">${snDate(c.finished_at)}</td><td>${c.person_id ? personLinkHtml(c.name, c.person_id) : escapeHtml(c.name)}</td>
        <td>${labels[c.field] || c.field}</td><td class="small">${c.field === 'new' ? '' : escapeHtml(val(c.field, c.old))}</td><td class="small">${escapeHtml(val(c.field, c.new))}</td></tr>`).join('')
        : `<tr><td colspan="5" class="text-muted">Prva provjera bila je ${snDate(d.sync.first)} Svaka promjena kluba, stranke ili statusa mandata od tada bit će ovdje, s datumom provjere koja ju je zabilježila.</td></tr>`;

    // Mandates on hold and ended.
    const dormant = d.members.filter(m => m.status === 'mirovanje');
    document.getElementById('sdDormant').innerHTML = dormant.map(m => `<tr>
        <td>${snPerson(m)}${snSaborLink(m)}</td><td>${escapeHtml(m.party_abbr || 'nezavisni')}</td>
        <td>${snSubstituteHtml(m, active)}</td>
        <td class="small text-muted">${escapeHtml(m.mandate_changes)}</td></tr>`).join('');
    const ended = d.members.filter(m => m.status === 'zavrsen');
    document.getElementById('sdEnded').innerHTML = ended.map(m => `<tr>
        <td>${snPerson(m)}${snSaborLink(m)}</td><td>${escapeHtml(m.party_abbr || 'nezavisni')}</td>
        <td class="text-nowrap">${snDate(m.mandate_end)}</td>
        <td class="small text-muted">${escapeHtml(m.mandate_changes)}</td></tr>`).join('');
    renderSdTable();
}

function renderSdTable() {
    const d = _sd.data;
    const q = (document.getElementById('sdSearch').value || '').trim().toLowerCase();
    const st = document.getElementById('sdStatus').value;
    const rows = d.members.filter(m => (!st || m.status === st)
        && (_sd.club == null || m.club === _sd.club)
        && (!q || `${m.name} ${m.party} ${m.party_abbr} ${m.club} ${m.district}`.toLowerCase().includes(q)));
    document.getElementById('sdClubBadge').innerHTML = _sd.club != null
        ? `<span class="badge text-bg-secondary" role="button" id="sdClubClear">${escapeHtml(snShortClub(_sd.club))} <i class="bi bi-x"></i></span>` : '';
    const clr = document.getElementById('sdClubClear');
    if (clr) clr.onclick = () => { _sd.club = null; renderSaborToday(); };
    document.getElementById('sdCount').textContent = `${rows.length} zastupnika`;
    document.getElementById('sdRows').innerHTML = rows.map(m => `<tr${m.status !== 'aktivan' ? ' class="text-muted"' : ''}>
        <td>${snPerson(m)}${snSaborLink(m)}${m.stands_in_for ? `<div class="small text-muted">zamjenjuje: ${escapeHtml(m.stands_in_for)}</div>` : ''}</td>
        <td>${escapeHtml(m.party || 'nezavisni')}</td>
        <td>${escapeHtml(snShortClub(m.club)) || '–'}${m.switched ? ' <i class="bi bi-shuffle text-warning" title="Promijenio/la klub"></i>' : ''}</td>
        <td class="text-nowrap">${escapeHtml(m.district)}</td>
        <td>${SN_STATUS_LABELS[m.status]}</td></tr>`).join('');
}
