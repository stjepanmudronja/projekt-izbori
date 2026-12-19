// Party colours and logos: the one place both come from.
// Part of the site script, split from templates/index.html; the files load
// in the order index.html lists them and share one global scope.

// ---- Colours (docs/frontend.md, "Party colours") ----
// {key: [colours in order of preference]}. The first is the party's colour on
// this site; the others stand in where a bigger party in the same legend
// already has a colour too close to it, and after them come lighter and darker
// shades of its own colours. Read from the logos in static/img/logos, or from
// Wikidata (P465, CC0) where PARTY_COLOR_WIKIDATA says so.
// Where two parties that often meet would look alike (DP and HDZ, Most and SDP,
// IDS and HSS), the smaller one starts from a shade, marked below, so that it
// has the same colour on every page.
const PARTY_COLORS = {
    'HDZ': ['#245ba7', '#cc1c24'],
    'SDP': ['#ee161f'],
    'MOST': ['#f67038', '#e85726'],                    // lighter shade of #e85726
    'DP': ['#8cbcec', '#005bac', '#ee171f'],           // lighter shade of #005bac
    'MOŽEMO!': ['#c3d746'],
    'DOMINO': ['#000000', '#e1001a'],
    'CENTAR': ['#0a7ac2'],
    'FOKUS': ['#05aaca', '#2b2e7b'],
    'DRITO': ['#f9ae42', '#000000'],
    'HSS': ['#02b14b'],
    'IDS': ['#0a7d35', '#0cb14b'],                     // darker shade of #0cb14b
    'HNS': ['#ff931e', '#dc1e22', '#1e4ea0'],          // logo is SDP's red and HDZ's blue: Wikidata's orange first
    'HSLS': ['#fee702', '#2056ae', '#ed1c24'],         // the logo's yellow: its blue is HDZ's
    'HSU': ['#7a6fd0', '#2e3192', '#ed1c24'],          // lighter shade of #2e3192
    'SDSS': ['#81121e', '#2d3c8c', '#d71e32'],         // darker shade of #d71e32
    'HRVATSKI SUVERENISTI': ['#f29a9e', '#dc020a', '#004ea0'],  // lighter shade of #dc020a
    'HSP': ['#00248d', '#de0000', '#010001'],
    'HSP - 1861': ['#0083f7', '#fc0200'],
    'A - HSP': ['#00298c', '#dd0000'],
    'NPS': ['#6dbb6b', '#0f2738', '#3a95d2'],
    'DO I SIP': ['#cf1f61'],
    'START': ['#d32620'],
    'BM 365': ['#5f9e42', '#3a3a90', '#e23123'],
    'ŽIVI ZID': ['#ffd10c', '#2d323d'],
    'REPUBLIKA': ['#f3c300', '#4c4b53', '#910000'],
    'RF': ['#c8282a', '#231f20'],
    'NOVA LJEVICA': ['#df2027', '#231f20'],
    'BUZ': ['#ffcb05', '#8c1e1b'],
    'LS': ['#0303fa', '#fff200'],
    'NHR': ['#14519a', '#eb2535'],
    'LISTA ZA RIJEKU': ['#fddd16', '#01589f', '#b4191c'],
    'PRAVO I PRAVDA': ['#203d71', '#ce171c'],
    'DIREKT': ['#ff3793', '#13b9f9', '#6cbe45'],
    'KLJUČ HRVATSKE': ['#e4bc42', '#4e4e64'],
    'OIP': ['#252a55', '#8f191f'],
    'SOCIJALDEMOKRATI': ['#0154a4', '#e21a22'],
    'DEMOKRATI': ['#b10619'],
    'NLM': ['#064fa0', '#ec1c24'],
    'SBHS': ['#00adef', '#ed1c24', '#231f20'],
    'PROMIJENIMO HRVATSKU': ['#753bbd', '#000000'],
    'SNS': ['#003c6e', '#e31e24'],
    'PIRATSKA STRANKA': ['#000000'],
    'SRĐ JE GRAD': ['#211f20'],
    'ZAGREB JE NAŠ!': ['#438bc2', '#0062ac'],
    'SRP': ['#ff0000', '#ffff00'],
    'GLAS': ['#067cbf'],
    'HRAST': ['#5299e1'],
    'HDS': ['#1974d2'],
    'REFORMISTI': ['#692783'],
    'ZS': ['#004953'],
    'HOP': ['#ff0000'],
    'NEZAVISNI': ['#9e9e9e'],                          // no party: grey
};
// No usable logo on Wikimedia Commons (or, for HNS, one whose colours are taken).
const PARTY_COLOR_WIKIDATA = ['MOST', 'IDS', 'HNS', 'GLAS', 'HRAST', 'HDS', 'REFORMISTI', 'ZS', 'HOP'];
// Old names and full names of the parties above (their colour follows them).
const PARTY_COLOR_ALIASES = {
    'HRVATSKA DEMOKRATSKA ZAJEDNICA': 'HDZ', 'SOCIJALDEMOKRATSKA PARTIJA HRVATSKE': 'SDP', 'SKH-SDP': 'SDP',
    'MOST NEZAVISNIH LISTA': 'MOST', 'DPMŠ': 'DP', 'DOMOVINSKI POKRET': 'DP', 'DOMOVINSKI POKRET MIROSLAVA ŠKORE': 'DP',
    'MOŽEMO': 'MOŽEMO!', 'HRVATSKA NARODNA STRANKA': 'HNS', 'HRVATSKA SELJAČKA STRANKA': 'HSS',
    'ISTARSKI DEMOKRATSKI SABOR': 'IDS', 'HRVATSKA SOCIJALNO-LIBERALNA STRANKA': 'HSLS',
    'DOM I NACIONALNO OKUPLJANJE': 'DOMINO', 'SUVERENISTI': 'HRVATSKI SUVERENISTI',
    'HRVATSKA STRANKA PRAVA': 'HSP', 'HSP-1861': 'HSP - 1861', 'HSP 1861': 'HSP - 1861',
    'HRVATSKA STRANKA PRAVA - 1861': 'HSP - 1861', 'HRVATSKA STRANKA PRAVA - 1861 - HSP - 1861': 'HSP - 1861',
    'HRVATSKA STRANKA PRAVA - 1861 - HSP-1861': 'HSP - 1861', 'HRVATSKA STRANKA PRAVA-1861 - HSP-1861': 'HSP - 1861',
    'AUTOHTONA - HRVATSKA STRANKA PRAVA': 'A - HSP', 'AUTOHTONA - HRVATSKA STRANKA PRAVA - A - HSP': 'A - HSP',
    'AUTOHTONA - HRVATSKA STRANKA PRAVA - DRAŽEN KELEMINEC': 'A - HSP',
    '"DALIJA OREŠKOVIĆ I LJUDI S IMENOM I PREZIMENOM"': 'DO I SIP', '"DO I SIP"': 'DO I SIP',
    '"DALIJA OREŠKOVIĆ I LJUDI S IMENOM I PREZIMENOM" - "DO I SIP"': 'DO I SIP',
    'STRANKA ANTIKORUPCIJE': 'START',                  // "…, RAZVOJA I TRANSPARENTNOSTI - START"
    '"BANDIĆ MILAN 365 - STRANKA RADA I SOLIDARNOSTI"': 'BM 365', 'BANDIĆ MILAN 365 - STRANKA RADA I SOLIDARNOSTI': 'BM 365',
    '"BANDIĆ MILAN 365 - STRANKA RADA I SOLIDARNOSTI" - "365 STRANKA RADA I SOLIDARNOSTI"': 'BM 365',
    '"BANDIĆ MILAN 365 - STRANKA RADA I SOLIDARNOSTI" - "STRANKA RADA I SOLIDARNOSTI"': 'BM 365',
    'RADNIČKA FRONTA': 'RF', 'BLOK UMIROVLJENICI ZAJEDNO': 'BUZ', 'LIBERALNA STRANKA': 'LS',
    'NEOVISNI ZA HRVATSKU': 'NHR', 'NEZAVISNA PLATFORMA SJEVERA': 'NPS', 'SRPSKA NARODNA STRANKA': 'SNS',
    'SAMOSTALNA DEMOKRATSKA SRPSKA STRANKA': 'SDSS', 'HRVATSKA STRANKA UMIROVLJENIKA': 'HSU',
    'SOCIJALISTIČKA RADNIČKA PARTIJA HRVATSKE': 'SRP', 'GRAĐANSKO-LIBERALNI SAVEZ': 'GLAS',
    'NARODNA STRANKA - REFORMISTI': 'REFORMISTI', 'HRVATSKA DEMOKRŠĆANSKA STRANKA': 'HDS',
    'HRVATSKI OSLOBODILAČKI POKRET': 'HOP', 'ZAGORSKA STRANKA': 'ZS', 'ODLUČNOST I PRAVEDNOST': 'OIP',
    'NEZAVISNA LISTA MLADIH': 'NLM', 'HRAST - POKRET ZA USPJEŠNU HRVATSKU': 'HRAST',
    'SLAVONSKO-BARANJSKA HRVATSKA STRANKA': 'SBHS',
};
// Every other party: muted on purpose, so nothing reads as a party it is not.
const MAP_PALETTE = ['#8e44ad', '#b35806', '#16a085', '#795548', '#ec407a', '#7f8c8d', '#9e9d24', '#5d4037',
                     '#c2185b', '#607d8b', '#6a1b9a', '#00838f', '#bf8f00', '#4a6572', '#a1887f', '#d81b60'];

// ---- Presidential candidates ----
// [candidate, the party named first among their proposers] in result order;
// null: an independent, or a party with no colour here. 2005-2024 from DIP's
// "Lista kandidata za predsjednika Republike Hrvatske" (izbori.hr archive,
// kandidatura/k_01_00_0000.pdf), 1997 from the official result. DIP's archive
// has no such list for 1992 and 2000: there it is the party each stood for.
const PRESIDENTIAL_PROPOSERS = {
    1992: [['FRANJO TUĐMAN', 'HDZ'], ['DRAŽEN BUDIŠA', 'HSLS'], ['SAVKA DABČEVIĆ-KUČAR', 'HNS'], ['DOBROSLAV PARAGA', 'HSP'],
           ['SILVIJE DEGEN', null], ['MARKO VESELICA', null], ['IVAN CESAR', null], ['ANTUN VUJIĆ', null]],
    1997: [['FRANJO TUĐMAN', 'HDZ'], ['ZDRAVKO TOMAC', 'SDP'], ['VLADIMIR GOTOVAC', 'HSLS']],
    2000: [['STJEPAN MESIĆ', 'HNS'], ['DRAŽEN BUDIŠA', 'HSLS'], ['MATE GRANIĆ', 'HDZ'], ['SLAVEN LETICA', null],
           ['ANTO ĐAPIĆ', 'HSP'], ['ANTE LEDIĆ', null], ['TOMISLAV MERČEP', null], ['ANTE PRKAČIN', null], ['ZVONIMIR ŠEPAROVIĆ', null]],
    2005: [['STJEPAN MESIĆ', 'SDP'], ['JADRANKA KOSOR', 'HDZ'], ['BORIS MIKŠIĆ', null], ['ĐURĐA ADLEŠIĆ', 'HSLS'],
           ['SLAVEN LETICA', null], ['LJUBO ĆESIĆ', null], ['IVIĆ PAŠALIĆ', null], ['ANTO KOVAČEVIĆ', null],
           ['MIROSLAV BLAŽEVIĆ', null], ['MIROSLAV RAJH', null], ['DORIS KOŠTA', null], ['MLADEN KEŠER', null], ['TOMISLAV PETRAK', null]],
    2009: [['IVO JOSIPOVIĆ', 'SDP'], ['MILAN BANDIĆ', null], ['ANDRIJA HEBRANG', 'HDZ'], ['NADAN VIDOŠEVIĆ', null],
           ['VESNA PUSIĆ', 'HNS'], ['DRAGAN PRIMORAC', null], ['MIROSLAV TUĐMAN', null], ['DAMIR KAJIN', 'IDS'],
           ['JOSIP JURČEVIĆ', null], ['BORIS MIKŠIĆ', null], ['VESNA ŠKARE OŽBOLT', null], ['SLAVKO VUKŠIĆ', null]],
    2014: [['IVO JOSIPOVIĆ', 'SDP'], ['KOLINDA GRABAR-KITAROVIĆ', 'HDZ'], ['IVAN SINČIĆ', 'ŽIVI ZID'], ['MILAN KUJUNDŽIĆ', null]],
    2019: [['ZORAN MILANOVIĆ', 'SDP'], ['KOLINDA GRABAR-KITAROVIĆ', 'HDZ'], ['MIROSLAV ŠKORO', null], ['MISLAV KOLAKUŠIĆ', null],
           ['DARIO JURIČAN', null], ['DALIJA OREŠKOVIĆ', null], ['IVAN PERNAR', null], ['KATARINA PEOVIĆ', 'RF'],
           ['DEJAN KOVAČ', 'HSLS'], ['ANTO ĐAPIĆ', null], ['NEDJELJKO BABIĆ', null]],
    2024: [['ZORAN MILANOVIĆ', 'SDP'], ['DRAGAN PRIMORAC', 'HDZ'], ['MARIJA SELAK RASPUDIĆ', null], ['IVANA KEKIN', 'MOŽEMO!'],
           ['TOMISLAV JONJIĆ', null], ['MIRO BULJ', 'MOST'], ['BRANKA LOZO', 'DOMINO'], ['NIKO TOKIĆ KARTELO', null]],
};
const CANDIDATE_NEUTRALS = ['#8d6e63', '#78909c', '#b8a06a', '#b57f8a', '#5b5f6b', '#c9d1d6', '#6e7a45', '#dcbfa8', '#4e342e', '#9a7fb0'];

// ---- Telling colours apart ----
// Distance in OKLab x 100; under PARTY_COLOR_NEAR two fills in one legend are
// hard to tell apart (HDZ's and Centar's blue are 8.9, SDP's and Most's own orange 7.4).
const PARTY_COLOR_NEAR = 8;
const _oklab = {};
function colorLab(h) {
    if (_oklab[h]) return _oklab[h];
    const n = parseInt(h.slice(1), 16);
    const [r, g, b] = [n >> 16, (n >> 8) & 255, n & 255].map(v => { const c = v / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459945 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return (_oklab[h] = [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
                         1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
                         0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]);
}
function colorDistance(a, b) {
    const x = colorLab(a), y = colorLab(b);
    return 100 * Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
}
// The first of `options` far enough from every colour in `used`; if none is, the farthest.
function pickApart(options, used) {
    const gap = c => Math.min(Infinity, ...used.map(u => colorDistance(u, c)));
    return options.find(c => gap(c) >= PARTY_COLOR_NEAR)
        || options.reduce((best, c) => (gap(c) > gap(best) ? c : best), options[0]);
}
function colorMix(hex, to, share) {
    const p = h => { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
    const a = p(hex), b = p(to);
    return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * share).toString(16).padStart(2, '0')).join('');
}
// A party's own colours, then lighter and darker shades of them.
function partyColorOptions(colors) {
    const shades = [['#ffffff', 0.4], ['#000000', 0.4], ['#ffffff', 0.6], ['#000000', 0.6]];
    return [...colors, ...shades.flatMap(([to, share]) => colors.map(c => colorMix(c, to, share)))];
}

// ---- Looking a name up ----
// A person's name with or without the hyphen ("Grabar Kitarović").
const _personKey = s => String(s).toUpperCase().replace(/[\s-]+/g, ' ').trim();
const _presidential = {};
// One year's candidates with their colours, the same in every view and round.
function presidentialColors(year) {
    if (_presidential[year]) return _presidential[year];
    const list = PRESIDENTIAL_PROPOSERS[year] || [], out = {}, used = [];
    list.forEach(([name, party]) => {
        const own = party && PARTY_COLORS[party][0];
        if (own && used.every(u => colorDistance(u, own) >= PARTY_COLOR_NEAR)) used.push(out[_personKey(name)] = own);
    });
    list.forEach(([name]) => {
        const k = _personKey(name);
        if (!out[k]) used.push(out[k] = pickApart(CANDIDATE_NEUTRALS, used));
    });
    return (_presidential[year] = out);
}

// The PARTY_COLORS key of a party list or coalition, or null: the first-named
// party decides ("HDZ, HSLS" is HDZ's), by its key, its abbreviation after
// " - " or its full name.
function partyColorKey(name) {
    if (!name) return null;
    const tidy = s => s.toUpperCase().replace(/\s+/g, ' ').trim();
    const looked = k => (PARTY_COLORS[k] ? k : PARTY_COLOR_ALIASES[k] || null);
    const whole = looked(tidy(String(name)));
    if (whole) return whole;
    const first = tidy(String(name).trim().split(/\s*[,\n]\s*/)[0]);
    if (looked(first)) return looked(first);
    // A joint ticket written "HSLS-HNS-SDP": every part a known party, the first leads.
    const ticket = first.split('-');
    if (ticket.length > 1 && ticket.every(t => looked(t))) return looked(ticket[0]);
    const segs = first.split(/\s+[-–]\s+/).map(x => x.trim()).filter(Boolean);
    if (segs.length > 1) {
        // "… - A - HSS", "… - 1861 - HSP - 1861": a compound abbreviation is another party.
        const last = segs[segs.length - 1], prev = segs[segs.length - 2];
        if (!/^[A-ZČĆŽŠĐ0-9!]{1,5}$/.test(prev) && looked(last)) return looked(last);
        if (looked(segs[0]) && segs.length === 2) return looked(segs[0]);
    }
    return null;
}

// The colour of a presidential candidate in `year` (their last run without one), or null.
function candidateColor(name, year) {
    const k = _personKey(name);
    const years = year ? [+year] : Object.keys(PRESIDENTIAL_PROPOSERS).reverse();
    for (const y of years) { const c = presidentialColors(y)[k]; if (c) return c; }
    return null;
}

// One name's own colour, or null. For a legend use colorsForParties: it keeps
// the names in it apart.
function partyColor(name, year) {
    if (!name) return null;
    const key = partyColorKey(name);
    return key ? PARTY_COLORS[key][0] : candidateColor(name, year);
}

// An election's own year (a runoff's date can fall in the next calendar year).
function electionYearOf(el) {
    if (!el) return null;
    if (el.year) return +el.year;
    const m = String(el.election || '').match(/(\d{4})\s*$/);
    return m ? +m[1] : (el.date ? +String(el.date).slice(0, 4) : null);
}

// A light fill (HSLS's yellow) needs dark text on it.
function isLightColor(c) {
    const m = /^#([0-9a-f]{6})$/i.exec(c || '');
    if (!m) return false;
    const n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    return 0.299 * r + 0.587 * g + 0.114 * b > 165;
}

// Colours for one legend's names, given biggest first: a party whose colour is
// too close to a bigger one's takes its next colour or a shade; names without
// a colour of their own take the palette. `taken`: other colours on the chart.
function colorsForParties(names, year, taken = []) {
    const out = {}, used = [...taken];
    const rest = [];
    names.forEach(n => {
        if (out[n]) return;
        const key = partyColorKey(n);
        const c = key ? pickApart(partyColorOptions(PARTY_COLORS[key]), used) : candidateColor(n, year);
        if (c) used.push(out[n] = c); else rest.push(n);
    });
    let next = 0;
    rest.forEach(n => {
        if (out[n]) return;
        // Dozens of small parties outrun any palette: then the colours repeat in turn.
        const free = MAP_PALETTE.filter(c => used.every(u => colorDistance(u, c) >= PARTY_COLOR_NEAR));
        used.push(out[n] = free[0] || MAP_PALETTE[next++ % MAP_PALETTE.length]);
    });
    return out;
}

// ---- Logos (static/party_logos.json, by registry number; tools/fetch_party_logos.py) ----
let _partyLogos = null;
function loadPartyLogos() {
    if (!_partyLogos) {
        _partyLogos = fetch('/static/party_logos.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
    }
    return _partyLogos;
}
const partyLogoHtml = (logo, cls) => (logo
    ? `<img class="${cls}" src="/static/img/logos/${logo.file}" alt="" loading="lazy">` : '');
