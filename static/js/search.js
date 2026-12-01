// The top bar's search box: politicians, places and parties in one list
// (/api/search/all, webapp/search.py). Arrow keys move, Enter opens, Escape
// closes, "/" jumps to it; under 768px the box opens from an icon, over
// the top bar.
// Part of the site script; the files share one global scope.

const _ts = { timer: null, seq: 0, items: [], active: -1 };

function tsOpenItem(it) {
    tsClose();
    document.getElementById('topSearchInput').value = '';
    document.getElementById('topSearchResults').innerHTML = '';
    if (it.kind === 'person') navigateToPerson(it.name, it.id);
    else if (it.kind === 'place') {
        if (activateModule('place', { pushState: false, focusInput: false })) openPlace(it.id, { push: true });
    } else if (activateModule('parties', { pushState: false, focusInput: false })) {
        openParty(it.registry_number, { push: true });
    }
}

function tsClose() {
    const input = document.getElementById('topSearchInput');
    document.getElementById('topSearchResults').classList.remove('show');
    document.getElementById('topSearch').classList.remove('open');
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    _ts.active = -1;
}

function tsRender(d, q) {
    const box = document.getElementById('topSearchResults');
    const input = document.getElementById('topSearchInput');
    _ts.items = [];
    const item = (it, icon, label, sub) => {
        const i = _ts.items.push(it) - 1;
        return `<a href="#" class="ts-item" id="ts-${i}" data-ts="${i}" role="option"><i class="bi ${icon}"></i><span>${label}</span>${sub ? `<small>${sub}</small>` : ''}</a>`;
    };
    const group = (title, rows) => (rows.length ? `<div class="ts-head">${title}</div>${rows.join('')}` : '');
    const html = group('Političari', d.people.map(p => item({ kind: 'person', ...p }, 'bi-person',
            escapeHtml(docNameCase(p.name)), escapeHtml(p.label || ''))))
        + group('Općine i gradovi', d.places.map(p => item({ kind: 'place', ...p }, 'bi-house-door',
            escapeHtml(docNameCase(p.name)), escapeHtml(docPartyCase(p.county)))))
        + group('Stranke', d.parties.map(p => item({ kind: 'party', ...p }, 'bi-flag',
            escapeHtml(p.short_name || docPartyCase(p.name)),
            escapeHtml(p.short_name ? docPartyCase(p.name) : ''))));
    box.innerHTML = html || `<div class="ts-empty">Ništa za „${escapeHtml(q)}”.</div>`;
    box.classList.add('show');
    input.setAttribute('aria-expanded', 'true');
    _ts.active = -1;
}

async function tsSearch() {
    const q = document.getElementById('topSearchInput').value.trim();
    if (q.length < 2) { document.getElementById('topSearchResults').classList.remove('show'); return; }
    const seq = ++_ts.seq;
    let d;
    try {
        d = await fetch(`/api/search/all?q=${encodeURIComponent(q)}`).then(r => r.json());
    } catch (e) {
        return;
    }
    if (seq === _ts.seq) tsRender(d, q);      // an older, slower answer is dropped
}

function tsMove(step) {
    const n = _ts.items.length;
    if (!n) return;
    _ts.active = (_ts.active + step + n) % n;
    document.querySelectorAll('#topSearchResults .ts-item').forEach((a, i) => a.classList.toggle('active', i === _ts.active));
    const el = document.getElementById(`ts-${_ts.active}`);
    el.scrollIntoView({ block: 'nearest' });
    document.getElementById('topSearchInput').setAttribute('aria-activedescendant', el.id);
}

(function initTopSearch() {
    const input = document.getElementById('topSearchInput');
    const box = document.getElementById('topSearchResults');
    input.addEventListener('input', () => { clearTimeout(_ts.timer); _ts.timer = setTimeout(tsSearch, 180); });
    input.addEventListener('focus', () => { if (input.value.trim().length >= 2 && box.innerHTML) box.classList.add('show'); });
    input.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown') { e.preventDefault(); tsMove(1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); tsMove(-1); }
        else if (e.key === 'Enter') {
            e.preventDefault();
            const it = _ts.items[_ts.active >= 0 ? _ts.active : 0];
            if (it && box.classList.contains('show')) { tsOpenItem(it); input.blur(); }
        } else if (e.key === 'Escape') { tsClose(); input.blur(); }
    });
    box.addEventListener('click', e => {
        const a = e.target.closest('[data-ts]');
        if (!a) return;
        e.preventDefault();
        tsOpenItem(_ts.items[+a.dataset.ts]);
    });
    document.getElementById('topSearchOpen').addEventListener('click', () => {
        document.getElementById('topSearch').classList.add('open');
        input.focus();
    });
    document.addEventListener('pointerdown', e => {
        if (!e.target.closest('#topSearch')) tsClose();
    });
    // "/" anywhere outside a field jumps to the box.
    document.addEventListener('keydown', e => {
        if (e.key !== '/' || e.metaKey || e.ctrlKey || e.target.closest('input, textarea, select, [contenteditable]')) return;
        e.preventDefault();
        document.getElementById('topSearch').classList.add('open');
        input.focus();
    });
})();
