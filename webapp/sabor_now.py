"""Aktualno: the Sabor today and the political situation around it.

Unlike every other page these are not election results. The roster comes
from sabor.hr, re-read weekly by `sync_sabor` (SaborMember / SaborChange /
SaborSync, elections/models/current.py). Who backs the government is not
published anywhere as data: it is curated below (`SITUATION`), from the
news and the record of votes, and dated. Update it when the majority
changes; the page prints `as_of` and the sources.

/api/sabor-danas        the roster, clubs, switches, mandate changes, syncs
/api/politicka-situacija the curated situation joined to today's roster
"""
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict

from flask import jsonify

from webapp.core import app, db, static_cache
from webapp.women import name_gender

SYNC_EVERY_DAYS = 7     # how stale the roster may get before the server re-reads it
SYNC_CHECK_SECONDS = 3600
SABOR_SEATS = 151
MAJORITY = 76            # a majority of all MPs: confidence, no-confidence, budget
NO_CONFIDENCE_PROPOSERS = 31  # one fifth of MPs to table a motion
MINORITY_CLUB = 'Klub zastupnika nacionalnih manjina'

# ---------------------------------------------------------------------------
# Curated: who is in the governing majority. Keyed by club (as sabor.hr names
# it) and, where an MP differs from their club, by sabor.hr slug. Blocs:
# 'vecina' (votes with the government), 'oporba', 'neodredeno' (not known).
# ---------------------------------------------------------------------------
SITUATION = {
    'as_of': '2026-12-18',
    'government': 'Vlada Andreja Plenkovića',
    'club_bloc': {
        'Klub zastupnika Hrvatske demokratske zajednice': 'vecina',
        'Klub zastupnika Hrvatske socijalno-liberalne stranke i nezavisnog zastupnika Vladimira Bileka': 'vecina',
        'Klub zastupnika Nezavisni i HSU': 'vecina',
        # All three voted for the 2027 budget; HDZ confirms talks with them.
        'Klub zastupnika Nezavisne platforme Sjevera i nezavisnog zastupnika Branka Kolarića': 'neodredeno',
    },
    # MPs whose bloc is not their club's. The press's 79 before DP left was
    # these 71 and DP's club of eight; DOMiNO left the majority in Nov 2024.
    'member_bloc': {
        'stromar-predrag-11-saziv': 'vecina',      # HNS, elected on HDZ's list
        'corva-marin-11-saziv': 'vecina',          # minority MPs outside SDSS
        'jankovics-robert-11-saziv': 'vecina',
        'hodzic-armin-11-saziv': 'vecina',
        'kajtazi-veljko-11-saziv': 'vecina',
        'zurovec-dario-11-saziv': 'vecina',        # named in the 79 (Glas Istre, 18 Dec 2026)
        'vuletic-darko-11-saziv': 'vecina',
        # DP's club: the other five stay with Penava, in opposition.
        'dabro-josip-11-saziv': 'neodredeno',
        'mesic-ivica-11-saziv': 'neodredeno',
        'kukavica-ivica-11-saziv': 'neodredeno',
    },
    # How the count stands, for the method note under the page.
    'basis': 'Do izlaska DP-a mediji su navodili većinu od 79 zastupnika: današnjih 71 i osam iz Kluba DP-a. '
             'Neodređeno je šest zastupnika: Dabro, Mesić i Kukavica iz Kluba DP-a te Kolarić, Baksa i Bilić, '
             'koji su glasovali za proračun, a potporu novoj većini nisu javno potvrdili. Popis nove većine '
             'nije objavljen.',
    # MPs the news names as deciding a close vote; shown as "ključni".
    'key_members': {
        'dabro-josip-11-saziv': 'Kaže da nije izašao iz Kluba DP-a; HDZ računa na njega',
        'mesic-ivica-11-saziv': 'Ne prihvaća pristup dijela stranačkih kolega; HDZ računa na njega',
        'kukavica-ivica-11-saziv': 'Predsjednik Kluba DP-a; odluku najavio za 19. prosinca',
        'misic-predrag-11-saziv': 'Uz Penavu; gubi mandat ako se Ivan Šipić vrati u Sabor',
        'penava-ivan-11-saziv': 'Predsjednik DP-a; odveo stranku u oporbu',
        'kolaric-branko-11-saziv': 'Glasovao za proračun 2027.; HDZ s njim razgovara',
        'baksa-ivica-11-saziv': 'Glasovao za proračun 2027.; NPS traži da vrati mandat',
        'bilic-dubravko-11-saziv': 'Glasovao za proračun 2027.; izašao iz NPS-a, ističe stabilnost Vlade',
        'pupovac-milorad-11-saziv': 'SDSS: HDZ ne isključuje suradnju, dogovora nema',
        'jeckov-dragana-11-saziv': 'SDSS: HDZ ne isključuje suradnju, dogovora nema',
        'simpraga-anja-11-saziv': 'SDSS: HDZ ne isključuje suradnju, dogovora nema',
        'vucemilovic-vesna-11-saziv': 'Ne bi u većinu sa SDSS-om',
    },
    # Dated events, newest first. Short, in our own words, with the source.
    'events': [
        {
            'date': '2026-12-18',
            'title': 'HDZ najavljuje novu većinu, popis još nije objavljen',
            'text': 'Prema neslužbenim informacijama ministar Ivan Šipić vraća se u Sabor umjesto Predraga Mišića. '
                    'HDZ računa i na Josipa Dabru i Ivicu Mesića te na Kolarića, Baksu i Bilića. Većina bi se '
                    'mogla potvrditi 18. siječnja, kada se očekuje glasovanje o novom ministru poljoprivrede.',
            'source': 'Index.hr',
            'url': 'https://www.index.hr/vijesti/clanak/napokon-poznato-sto-je-odlucio-najmisteriozniji-dpovac/2870497.aspx',
        },
        {
            'date': '2026-12-17',
            'title': 'Plenković: Šušnjar i Šipić ostaju ministri',
            'text': 'Bačić je potvrdio razgovore s Kolarićem, Baksom i Bilićem. Dabro je zanijekao da su on i '
                    'Mesić izašli iz Kluba DP-a.',
            'source': 'tportal.hr',
            'url': 'https://www.tportal.hr/vijesti/clanak/dan-raspleta-u-domovinskom-pokretu-penava-pred-novinarima-plenkovic-slaze-novu-vecinu-20261218',
        },
        {
            'date': '2026-12-16',
            'title': 'DP izlazi iz Vlade i prelazi u oporbu',
            'text': 'Nakon smjene ministra poljoprivrede Davida Vlajčića Penava je pozvao dužnosnike DP-a da do '
                    '18. prosinca podnesu ostavke i najavio da odlazi s mjesta potpredsjednika Sabora.',
            'source': 'Index.hr',
            'url': 'https://www.index.hr/vijesti/clanak/video-penava-susnjar-i-sipic-se-nisu-pojavili-sve-mi-je-kristalno-jasno/2869393.aspx',
        },
        {
            'date': '2026-12-11',
            'title': 'Penava pita članstvo DP-a hoće li stranka izaći iz Vlade',
            'text': 'Povod je spor oko spomen-parka obitelji Zec. Bez osam zastupnika Kluba DP-a '
                    'vladajućoj većini ostaje 71 glas, pet manje od potrebnih 76. Zastupnici nemaju '
                    'obvezujući mandat, pa odluka stranke ne znači da će svih osam glasovati protiv Vlade.',
            'source': 'Index.hr',
            'url': 'https://www.index.hr/vijesti/clanak/penava-moze-izaci-iz-vlade-ali-moze-li-je-srusiti/2867599.aspx',
        },
        {
            'date': '2026-12-01',
            'title': 'Sabor izglasao proračun za 2027. s 82 glasa',
            'text': 'Za: vladajuća većina te oporbeni Branko Kolarić (nezavisni), Ivica Baksa i Dubravko '
                    'Bilić (NPS). Protiv 63, suzdržani troje zastupnika SDSS-a i Josip Jurčević. '
                    'Predsjedništvo NPS-a zatim je od Bakse i Bilića zatražilo da vrate mandate.',
            'source': 'tportal.hr (Hina)',
            'url': 'https://www.tportal.hr/vijesti/clanak/sabor-izglasao-proracun-za-iducu-godinu-evo-tko-ga-je-podrzao-a-tko-bio-protiv-20261201',
        },
    ],
    # Scenario presets for the calculator: per club or slug, the vote.
    # Mišić holds Šipić's seat, so Šipić's return is Mišić's seat voting "za".
    'scenarios': [
        {'key': 'sada', 'label': 'Samo potvrđeni glasovi', 'set': {}},
        {'key': 'nova-vecina', 'label': 'Većina na koju računa HDZ',
         'set': {'dabro-josip-11-saziv': 'za', 'mesic-ivica-11-saziv': 'za', 'misic-predrag-11-saziv': 'za',
                 'club:Klub zastupnika Nezavisne platforme Sjevera i nezavisnog zastupnika Branka Kolarića': 'za'}},
        {'key': 'bez-sipica', 'label': 'Isto, ali Šipić ostaje ministar',
         'set': {'dabro-josip-11-saziv': 'za', 'mesic-ivica-11-saziv': 'za',
                 'club:Klub zastupnika Nezavisne platforme Sjevera i nezavisnog zastupnika Branka Kolarića': 'za'}},
        {'key': 'sdss', 'label': 'Bez DP-a, uz SDSS i trojicu oporbenih',
         'set': {'club:Klub zastupnika Domovinskog pokreta': 'protiv',
                 'club:Klub zastupnika Samostalne demokratske srpske stranke': 'za',
                 'club:Klub zastupnika Nezavisne platforme Sjevera i nezavisnog zastupnika Branka Kolarića': 'za'}},
    ],
}


# Curated explanations for a mandate the Sabor's own page leaves unexplained,
# keyed by sabor.hr slug. Shown where the substitute would be.
MANDATE_NOTES = {
    'dizdar-drazan-11-saziv': {
        'short': 'bez zamjenika',
        'text': 'Mandat u mirovanju od 20. rujna 2024., iz privatnih razloga. Zamjenik mora biti neizabrani '
                'kandidat iste stranke s iste liste, a Pravo i pravda na listi u I. jedinici nije imala nikoga osim '
                'Kolakušića i Dizdara. Kolakušić se nakon ostavke ne može vratiti u isti saziv (Mandatno-imunitetno '
                'povjerenstvo, 22. 10. 2024.), a Hasanbegović nije član stranke. Ustavni sud (ožujak 2025.): Sabor i '
                'dalje ima 151 zastupnika, jedan mandat je u mirovanju. Dizdar je mandat mogao aktivirati od ožujka '
                '2025., ali je rekao da se ne vraća.',
        'sources': [
            ('Mandatno-imunitetno povjerenstvo', 'https://www.sabor.hr/hr/radna-tijela/odbori-i-povjerenstva/izvjesce-mandatno-imunitetnog-povjerenstva-o-prijedlogu-0'),
            ('Novi list, 31. 3. 2025.', 'https://www.novilist.hr/novosti/hrvatska/neobicna-zavrzlama-ustavni-sud-odlucio-da-sabor-i-dalje-ima-151-zastupnika-kolakusicev-covjek-ne-vracam-se/'),
        ],
    },
}


def _clubs(club_field):
    return [c for c in (club_field or '').split('\n') if c.strip()]


def primary_club(club_field):
    """The club an MP counts under: minority MPs sit in the minorities' club
    and often a second one; the second says more about how they vote."""
    clubs = _clubs(club_field)
    others = [c for c in clubs if c != MINORITY_CLUB]
    return (others or clubs or [''])[0]


# The latest substitute named wins (Beroš: Blažanović, then Vrhovski). "zamjeniica" is sabor.hr's typo.
_SUBSTITUTE = re.compile(r'zamjeni+(?:k|ca) zastupni(?:ka|ce) je ([^;\n.]+)')
_STANDS_IN = re.compile(r'kao zamjeni(?:k|ca|ci) zastupni(?:ka|ce|ku|ci) ([^;\n.,]+)')


# Words that say nothing about which party: shared by most names.
_NAME_STOP = ('list', 'stran', 'hrvat', 'nezav', 'kandi', 'demok')


def _stems(text):
    return {w[:4] for w in re.findall(r'[a-zčćšđž!]+', (text or '').lower())
            if len(w) >= 4 and not w.startswith(_NAME_STOP)}


def left_list(party, party_abbr, elected_list, minority=''):
    """'stranka' when the MP's party today is not on the list that elected
    them, 'nezavisni' when they are independent after a party's list, else
    None. An independent may have stood on that list as one, so the page
    says only what the two names show, not that anyone left a party.

    sabor.hr keeps no party history, only today's party and the list of the
    election, so this compares the two names word by word (first four
    letters: the list is in the genitive, "Centar" -> "Centra"). A party
    founded during the term (DOMiNO, Drito) or an MP now independent after
    a party list reads as a change. A group of voters' or a minority
    candidate's list names no party, so an independent there has not moved.
    """
    el = (elected_list or '').strip().lower()
    if not el or el.startswith('kandidat'):
        return None
    if not party or party_abbr == 'NZ':
        # A minority seat's list is the minority's own (Bošnjaci zajedno!).
        return None if minority else 'nezavisni'
    words = _stems(party)
    if not words:
        return None
    listed = _stems(el)
    # "demokratska" is a stop word, so HDZ needs its other word: zajednica.
    if 'zaje' in {w[:4] for w in re.findall(r'[a-zčćšđž]+', party.lower())}:
        words.add('zaje')
        listed |= {w[:4] for w in re.findall(r'[a-zčćšđž]+', el) if w.startswith('zaje')}
    return None if words <= listed else 'stranka'


def _members():
    rows = db.session.execute(db.text("""
        select m.id, m.slug, m.first_name, m.last_name, m.status, m.party_abbr, m.party, m.club,
               m.previous_clubs, m.elected_list, m.district, m.minority, m.mandate_start, m.mandate_end,
               m.mandate_changes, m.person_id, m.first_seen, m.last_seen
        from elections_sabormember m where m.saziv = 11 order by m.last_name, m.first_name""")).mappings().all()
    out = []
    for r in rows:
        club = primary_club(r['club'])
        prev = list(r['previous_clubs'] or [])
        changes = r['mandate_changes'] or ''
        subs = _SUBSTITUTE.findall(changes)
        stands = _STANDS_IN.search(changes)
        out.append({
            'slug': r['slug'], 'name': f"{r['first_name']} {r['last_name']}",
            'first_name': r['first_name'], 'last_name': r['last_name'],
            'status': r['status'], 'party_abbr': r['party_abbr'] or '', 'party': r['party'] or '',
            'club': club, 'clubs': _clubs(r['club']), 'previous_clubs': prev,
            # Left a club while sitting: an active MP with a former club that is not today's.
            'switched': r['status'] == 'aktivan' and any(p not in _clubs(r['club']) for p in prev),
            'elected_list': r['elected_list'] or '', 'district': r['district'] or '',
            'left_list': r['status'] == 'aktivan' and left_list(r['party'], r['party_abbr'], r['elected_list'], r['minority']),
            'gender': name_gender(r['first_name']),
            'minority': r['minority'] or '',
            'mandate_start': r['mandate_start'].isoformat() if r['mandate_start'] else None,
            'mandate_end': r['mandate_end'].isoformat() if r['mandate_end'] else None,
            'mandate_changes': changes,
            'substitute': subs[-1].strip() if subs else None,
            'stands_in_for': stands.group(1).strip() if stands else None,
            'person_id': r['person_id'],
            'mandate_note': MANDATE_NOTES.get(r['slug']),
            'url': f"https://www.sabor.hr/hr/zastupnici/{r['slug']}",
        })
    return out


def _sync_info():
    last = db.session.execute(db.text("""
        select started_at, finished_at, members, changes from elections_saborsync
        where ok order by started_at desc limit 1""")).mappings().first()
    first = db.session.execute(db.text(
        "select min(started_at) from elections_saborsync where ok")).scalar()
    failed = db.session.execute(db.text("""
        select started_at, error from elections_saborsync where not ok
        and started_at > coalesce((select max(started_at) from elections_saborsync where ok), 'epoch')
        order by started_at desc limit 1""")).mappings().first()
    return {
        'last': last['finished_at'].isoformat() if last else None,
        'first': first.isoformat() if first else None,
        'failed': ({'at': failed['started_at'].isoformat(), 'error': failed['error']} if failed else None),
        'source': 'https://www.sabor.hr/hr/zastupnici/status-mandata',
    }


def _unfilled(members):
    """Dormant MPs whose seat no active MP holds: no substitute named, or one
    who is no longer active. Each is an empty seat in the hemicycle."""
    active = {m['name'] for m in members if m['status'] == 'aktivan'}
    return [{'name': m['name'], 'slug': m['slug'], 'party_abbr': m['party_abbr'], 'person_id': m['person_id'],
             'note': (m['mandate_note'] or {}).get('short') or 'bez zamjenika'}
            for m in members if m['status'] == 'mirovanje'
            and (not m['substitute'] or (m['substitute'] not in active and m['mandate_note']))]


@app.route('/api/sabor-danas')
@static_cache
def sabor_today():
    members = _members()
    active = [m for m in members if m['status'] == 'aktivan']
    clubs = defaultdict(list)
    for m in active:
        clubs[m['club']].append(m)
    club_rows = sorted(({
        'name': name or 'Bez kluba', 'key': name, 'count': len(ms),
        'parties': Counter(m['party_abbr'] or 'nezavisni' for m in ms).most_common(),
    } for name, ms in clubs.items()), key=lambda c: (-c['count'], c['name']))
    changes = db.session.execute(db.text("""
        select s.finished_at, c.field, c.old, c.new, m.slug, m.first_name || ' ' || m.last_name as name,
               m.person_id
        from elections_saborchange c join elections_saborsync s on s.id = c.sync_id
        join elections_sabormember m on m.id = c.member_id
        order by s.started_at desc, m.last_name limit 300""")).mappings().all()
    return jsonify({
        'seats': SABOR_SEATS,
        'members': members,
        'counts': dict(Counter(m['status'] for m in members)),
        'unfilled': _unfilled(members),
        'clubs': club_rows,
        'changes': [{**dict(c), 'finished_at': c['finished_at'].isoformat() if c['finished_at'] else None}
                    for c in changes],
        'sync': _sync_info(),
    })


def bloc_of(member):
    s = SITUATION
    return s['member_bloc'].get(member['slug']) or s['club_bloc'].get(member['club']) or 'oporba'


@app.route('/api/politicka-situacija')
@static_cache
def political_situation():
    everyone = _members()
    unfilled = _unfilled(everyone)
    members = [m for m in everyone if m['status'] == 'aktivan']
    for m in members:
        m['bloc'] = bloc_of(m)
        m['key_note'] = SITUATION['key_members'].get(m['slug'])
    blocs = Counter(m['bloc'] for m in members)
    s = SITUATION
    return jsonify({
        'as_of': s['as_of'], 'government': s['government'],
        'seats': SABOR_SEATS, 'active': len(members), 'majority': MAJORITY,
        'no_confidence_proposers': NO_CONFIDENCE_PROPOSERS,
        'basis': s['basis'],
        'blocs': dict(blocs),
        'unfilled': unfilled,
        'members': members,
        'events': s['events'],
        'scenarios': s['scenarios'],
        'sync': _sync_info(),
    })


# ---------------------------------------------------------------------------
# Weekly refresh, run by the site itself. macOS keeps launchd and cron out of
# ~/Documents without Full Disk Access, so the running server checks every
# hour whether the last successful sync is SYNC_EVERY_DAYS old and, if so,
# runs `manage.py sync_sabor` in a subprocess (Django stays out of this
# process). A run started in the last 3 hours, finished or not, holds off
# another, so a crash or a second server does not loop on sabor.hr.
# Log: logs/sync_sabor.log. tools/sync_sabor_weekly.sh does the same by hand.
# ---------------------------------------------------------------------------

def _sync_due():
    with app.app_context():
        row = db.session.execute(db.text("""
            select (select max(finished_at) from elections_saborsync where ok) as last_ok,
                   (select max(started_at) from elections_saborsync) as last_try,
                   now() as now""")).mappings().first()
        db.session.remove()
    if row['last_try'] and (row['now'] - row['last_try']).total_seconds() < 3 * 3600:
        return False
    return not row['last_ok'] or (row['now'] - row['last_ok']).days >= SYNC_EVERY_DAYS


def _sync_loop():
    root = app.root_path
    os.makedirs(os.path.join(root, 'logs'), exist_ok=True)
    while True:
        try:
            if _sync_due():
                with open(os.path.join(root, 'logs', 'sync_sabor.log'), 'a') as log:
                    log.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} (server)\n")
                    log.flush()
                    subprocess.run([sys.executable, 'manage.py', 'sync_sabor'], cwd=root,
                                   stdout=log, stderr=subprocess.STDOUT, timeout=3600)
        except Exception as e:  # never let the loop die
            print(f'sync_sabor scheduler: {e}', file=sys.stderr)
        time.sleep(SYNC_CHECK_SECONDS)


def start_sync_scheduler():
    threading.Thread(target=_sync_loop, name='sabor-sync', daemon=True).start()
