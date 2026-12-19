"""Council and county assembly candidates, 2021 and 2025, from DIP's archive.

    python manage.py import_local_candidates [--year 2025] [--dry-run]

Reads the PDFs `tools/fetch_local_candidates.py` saved under
Rezultati_lokalni_izbori/<year>/kandidati/ (one per body, see
local_candidates_parse) and stores every list's candidates as ListCandidate
rows: the list as imported from the results (matched by its parties, or by
"grupa birača" + leader), the body's municipality (a county assembly: only its
county), the place on the list and whether the candidate is its leader.

**People.** Tens of thousands of local names would fold namesakes from all
over the country into one Person if matched by name alone, so a candidate
joins an existing Person of the same name only when that person already
stood in the same county (as a local executive or council candidate,
list leader, or on a Sabor list of a district covering the county), or whose
only records are EU or presidential candidacies from 2013 on. Otherwise
a new Person is made, labelled with the town (or county) — the same label
the next election's run there finds again. A DIP birth-year suffix
("rođ. 1970.") is the label, as in the other importers. Namesakes born in one
year are printed with their home address: neither is stored, and the second
of them is labelled with the town.

Re-running replaces the years' rows: they are deleted first, with the people
left with no record, so a re-run links as a first run does (re-run both years
together, or the other year's people keep the labels they were given). Run `merge_person_aliases` and `split_persons` after.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from elections.importers.local_candidates_parse import check, parse, text_of
from elections.importers.name_utils import (clean_candidate_name, normalize_person_name, parse_person_name,
                                            split_birth_year, strip_birth_address, strip_diacritics)
from elections.models import County, ListCandidate, Municipality, Person

ROOT = Path(settings.BASE_DIR) / 'files' / 'Rezultati_lokalni_izbori'
YEARS = (2021, 2025)
KIND = {2021: {'01': 'skupstina', '03': 'vijece'}, 2025: {'06': 'skupstina', '08': 'vijece'}}
GROUP = 'KANDIDACIJSKA LISTA GRUPE BIRAČA'
FILE = re.compile(r'KandidRjeSlu_(\d\d)_(\d\d)_(\d{4})\.pdf$')


def letters(s):
    return re.sub(r'[^A-Z0-9]', '', strip_diacritics((s or '').upper()))


def loose(norm):
    """A hyphen never tells two people apart (BEUS-RICHEMBERGH = BEUS RICHEMBERGH)."""
    return ' '.join(norm.replace('-', ' ').split())


def place_key(s):
    return re.sub(r'[^A-Z]', '', strip_diacritics((s or '').upper()))


def label_case(name):
    """'DUGO SELO' -> 'Dugo Selo', 'ZAGREBAČKA ŽUPANIJA' -> 'Zagrebačka županija'."""
    if 'ŽUPANIJA' in name.upper():
        return name[:1].upper() + name[1:].lower()
    return ' '.join(w[:1].upper() + w[1:].lower() for w in name.split(' '))


def rows(sql, **kw):
    with connection.cursor() as c:
        c.execute(sql, kw)
        return c.fetchall()


class Command(BaseCommand):
    help = 'Import council and county assembly list candidates (2021, 2025) from DIP archive PDFs.'

    def add_arguments(self, parser):
        parser.add_argument('--year', type=int, choices=YEARS)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        years = [opts['year']] if opts['year'] else list(YEARS)
        with transaction.atomic():
            self.clear(years)
            for year in years:
                self.import_year(year)
            if opts['dry_run']:
                transaction.set_rollback(True)
                self.stdout.write('(dry run: rolled back)')

    def clear(self, years):
        """Delete the years' rows, and the people that leaves with no record,
        first: a re-run then links exactly as a first run does."""
        rows_ = ListCandidate.objects.filter(electoral_list__election_round__election__year__in=years)
        old = list(rows_.values_list('person_id', flat=True).distinct())
        rows_.delete()
        orphans = [pid for (pid,) in rows("""
            select p.id from elections_person p where p.id = any(%(ids)s)
              and not exists (select 1 from elections_candidacy c where c.person_id = p.id)
              and not exists (select 1 from elections_listholder h where h.person_id = p.id)
              and not exists (select 1 from elections_listcandidate l where l.person_id = p.id)
              and not exists (select 1 from elections_parliamentmember m where m.person_id = p.id)
              and not exists (select 1 from elections_sabormember s where s.person_id = p.id)""", ids=old)]
        Person.objects.filter(id__in=orphans).delete()
        self.stdout.write(f'cleared {years}: {len(old)} people on the lists, {len(orphans)} left with no record deleted')

    # ------------------------------------------------------------------ people
    def load_people(self, year):
        """Persons by normalized name, and the counties each has a record in
        (other years' list candidacies included, this year's not)."""
        self.by_name = defaultdict(list)
        for pid, norm, label in rows('select id, normalized_name, disambiguation from elections_person'):
            self.by_name[loose(norm)].append((pid, label))
        geo = defaultdict(set)
        # Executive races: district number = municipality pk (county pk for župan).
        for pid, cid in rows("""
                select c.person_id, case when et.slug in ('local_county_prefect', 'local_deputy_county_prefect') then ed.number else m.county_id end
                from elections_candidacy c
                join elections_electorallist el on el.id = c.electoral_list_id
                join elections_electoraldistrict ed on ed.id = el.district_id
                join elections_election e on e.id = ed.election_id
                join elections_electiontype et on et.id = e.election_type_id
                left join elections_municipality m on m.id = ed.number
                where et.slug in ('local_mayor', 'local_city_mayor', 'local_county_prefect',
                                  'local_deputy_mayor', 'local_deputy_city_mayor', 'local_deputy_county_prefect')"""):
            geo[pid].add(cid)
        # 1993/1997 wards are not used: decades back, and their people are
        # already a few namesakes each (one IVAN BABIĆ in wards of five counties).
        for pid, cid in rows("""select h.person_id, m.county_id from elections_listholder h
                                join elections_municipality m on m.id = h.municipality_id"""):
            geo[pid].add(cid)
        for pid, cid in rows("""select lc.person_id, lc.county_id from elections_listcandidate lc
                                join elections_electorallist el on el.id = lc.electoral_list_id
                                join elections_electionround er on er.id = el.election_round_id
                                join elections_election e on e.id = er.election_id where e.year <> %(y)s""", y=year):
            geo[pid].add(cid)
        # Sabor lists from 2015: the counties holding 5 %+ of the district's votes.
        district_counties = defaultdict(set)
        for eid, num, cid, share in rows("""
                with v as (
                    select ed.election_id eid, ed.number num, m.county_id cid, sum(lr.votes) votes
                    from elections_listresult lr
                    join elections_electorallist el on el.id = lr.electoral_list_id
                    join elections_electoraldistrict ed on ed.id = el.district_id
                    join elections_election e on e.id = ed.election_id
                    join elections_electiontype et on et.id = e.election_type_id
                    join elections_pollingstation ps on ps.id = lr.polling_station_id
                    join elections_municipality m on m.id = ps.municipality_id
                    join elections_county co on co.id = m.county_id
                    where et.slug = 'sabor' and e.year >= 2015 and ed.number <= 10 and co.code between '01' and '21'
                    group by 1, 2, 3)
                select eid, num, cid, votes::float / sum(votes) over (partition by eid, num) from v"""):
            if share >= 0.05:
                district_counties[(eid, num)].add(cid)
        for pid, eid, num in rows("""
                select c.person_id, ed.election_id, ed.number from elections_candidacy c
                join elections_electorallist el on el.id = c.electoral_list_id
                join elections_electoraldistrict ed on ed.id = el.district_id
                join elections_election e on e.id = ed.election_id
                join elections_electiontype et on et.id = e.election_type_id
                where et.slug = 'sabor' and e.year >= 2015 and ed.number <= 10"""):
            geo[pid] |= district_counties.get((eid, num), set())
        self.geo = geo
        # People with no place on record who may still be linked: those whose
        # every record is an EU or presidential candidacy from 2013 on. A 1990
        # chamber or a pre-2015 Sabor roster is too long ago to tell a
        # namesake from the same person (Ivan Babić 1990 is not Ivan Babić 2021).
        self.national = {pid for (pid,) in rows("""
            select c.person_id from elections_candidacy c
            join elections_electorallist el on el.id = c.electoral_list_id
            join elections_electionround er on er.id = el.election_round_id
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            group by 1
            having bool_and(et.slug in ('eu_parliament', 'presidential') and e.year >= 2013)""")}
        self.national -= {pid for (pid,) in rows('select person_id from elections_parliamentmember')}
        self.created = []
        # Bodies (vijeće / skupština) each person already stands for this year:
        # nobody is on two councils' lists, or two lists of one body, in one
        # election, so a second such row is a namesake.
        self.standing = defaultdict(set)

    # Printed name with address -> person, over both years of one run: the
    # address tells the two apart but is not stored.
    addressed = {}

    def person(self, printed, county_id, place_label, kind):
        bare, has_address = strip_birth_address(printed)
        if has_address:
            key = (county_id, letters(printed))
            if key not in self.addressed:
                self.addressed[key] = self._pick_addressed(clean_candidate_name(bare), county_id, place_label, kind)
            self.standing[self.addressed[key]].add(kind)
            return self.addressed[key]
        bare, birth = split_birth_year(clean_candidate_name(re.sub(r'\s+-\s+', '-', printed)))
        norm = normalize_person_name(bare)
        found = [(p, l) for p, l in self.by_name.get(loose(norm), []) if kind not in self.standing[p]]
        names = {l for _, l in self.by_name.get(loose(norm), [])}
        pid = self._pick(found, names, bare, norm, birth, county_id, place_label)
        self.standing[pid].add(kind)
        return pid

    def _pick_addressed(self, bare, county_id, place_label, kind):
        """The county's unlabelled person of the name, if not on a list of this
        kind yet; else a new one, labelled with the town."""
        norm = normalize_person_name(bare)
        known = self.by_name.get(loose(norm), [])
        for p, l in known:
            if l == '' and county_id in self.geo.get(p, ()) and kind not in self.standing[p]:
                return p
        names = {l for _, l in known}
        label, n = '' if '' not in names else place_label, 1
        while label in names:
            n += 1
            label = f'{place_label} ({n})'
        return self.new(bare, norm, label, county_id)

    def _pick(self, found, names, bare, norm, birth, county_id, place_label):
        if birth:
            pid = next((p for p, l in found if l == birth), None)
            return pid or self.new(bare, norm, birth, county_id)
        same = [(p, l) for p, l in found if county_id in self.geo.get(p, ())]
        if same:
            return sorted(same, key=lambda x: (x[1] != '', x[0]))[0][0]
        plain = [p for p, l in found if l == '']
        if plain and not self.geo.get(plain[0]) and (plain[0] in self.national or plain[0] in self.created):
            self.geo[plain[0]].add(county_id)
            return plain[0]
        if '' not in names:
            return self.new(bare, norm, '', county_id)
        pid = next((p for p, l in found if l == place_label), None)
        if pid:
            return pid
        label, n = place_label, 1
        while label in names:                   # two of one name on this town's lists
            n += 1
            label = f'{place_label} ({n})'
        return self.new(bare, norm, label, county_id)

    def new(self, bare, norm, label, county_id):
        first, last = parse_person_name(bare)
        p = Person.objects.create(first_name=first, last_name=last, normalized_name=norm, disambiguation=label)
        self.by_name[loose(norm)].append((p.id, label))
        self.geo[p.id].add(county_id)
        self.created.append(p.id)
        return p.id

    # ------------------------------------------------------------------ places and lists
    def body_lists(self, year, kind, muni_ids, county_id):
        slugs = ('local_county_assembly',) if kind == 'skupstina' else ('local_city_council', 'local_municipal_council')
        if kind == 'skupstina':
            where, arg = 'm.county_id = %(place)s', county_id
        else:
            where, arg = 'ps.municipality_id = any(%(place)s)', list(muni_ids)
        return rows(f"""
            select distinct el.id, el.name from elections_listresult lr
            join elections_electorallist el on el.id = lr.electoral_list_id
            join elections_pollingstation ps on ps.id = lr.polling_station_id
            join elections_municipality m on m.id = ps.municipality_id
            join elections_electionround er on er.id = el.election_round_id and er.round_number = 1
            join elections_election e on e.id = er.election_id
            join elections_electiontype et on et.id = e.election_type_id
            where e.year = %(y)s and et.slug = any(%(slugs)s) and {where}""", y=year, slugs=list(slugs), place=arg)

    def import_year(self, year):
        folder = ROOT / str(year) / 'kandidati'
        towns = json.loads((folder / 'towns.json').read_text())
        counties = {c.code: c for c in County.objects.all()}
        munis = defaultdict(list)
        for m in Municipality.objects.exclude(type='sažetak'):
            munis[(m.county_id, place_key(m.name))].append(m)
        zagreb = Municipality.objects.get(name='GRAD ZAGREB')

        self.load_people(year)

        stats = defaultdict(int)
        problems = []
        new_rows = []
        # Councils before assemblies, so a new person is labelled with the
        # town, which the county's assembly list then finds by county.
        pdfs = sorted(folder.glob('KandidRjeSlu_*.pdf'),
                      key=lambda f: (KIND[year][FILE.search(f.name).group(1)] == 'skupstina', f.name))
        for pdf in pdfs:
            kind_code, ccode, tcode = FILE.search(pdf.name).groups()
            kind = KIND[year][kind_code]
            county = counties[ccode]
            if kind == 'skupstina' and ccode == '21':
                kind, muni = 'vijece', zagreb         # Grad Zagreb's Gradska skupština is its city council
            elif kind == 'skupstina':
                muni = None
            else:
                name = towns.get(tcode, [''])[0]
                cands = munis.get((county.id, place_key(name)), [])
                if len(cands) != 1:
                    problems.append(f'{pdf.name}: town {name!r} matches {len(cands)}')
                    continue
                muni = cands[0]
            body = parse(text_of(pdf))
            problems += [f'{pdf.name}: {p}' for p in check(body)]
            lists = self.body_lists(year, kind, [muni.id] if muni else [], county.id)
            by_key = {letters(n): lid for lid, n in lists}
            used = set()
            matched = []
            place_label = label_case(muni.name if muni else county.name)
            for l in body['lists']:
                key = letters(' '.join(l['header']))
                if l['header'] and l['header'][0].upper().startswith(GROUP) and l['holder']:
                    key = letters(' '.join(l['header']) + ' ' + l['holder'])
                lid = by_key.get(key)
                if lid in used:
                    lid = None
                if lid is None:
                    # A list printed a little differently: the one whose key
                    # contains this one's, or the reverse, if exactly one.
                    near = [v for k, v in by_key.items() if v not in used and (key in k or k in key) and min(len(k), len(key)) > 6]
                    lid = near[0] if len(near) == 1 else None
                if lid is None:
                    problems.append(f'{pdf.name}: no list for {" / ".join(l["header"])[:70]!r} ({l["holder"]})')
                    stats['lists_missing'] += 1
                    continue
                used.add(lid)
                stats['lists'] += 1
                holder_key = normalize_person_name(clean_candidate_name(l['holder'] or ''))
                matched.append((lid, holder_key, l['candidates']))
            # People in order of place on the list, over all the body's lists,
            # so where one name stands twice the higher place (likelier the
            # known politician) gets the existing person (Tomašević, Zagreb
            # 2025: 1st on Možemo's list, a namesake 46th on Bernardić's).
            flat = sorted(((pos, i, lid, hk, printed) for i, (lid, hk, cands) in enumerate(matched)
                           for pos, printed in cands), key=lambda x: (x[0], x[1]))
            for pos, _i, lid, holder_key, printed in flat:
                pid = self.person(printed, county.id, place_label, kind)
                new_rows.append(ListCandidate(
                    electoral_list_id=lid, municipality=muni, county=county, person_id=pid, position=pos,
                    holder=normalize_person_name(clean_candidate_name(printed)) == holder_key,
                    printed_name=strip_birth_address(printed)[0][:300]))
            unmatched = [n for lid, n in lists if lid not in used]
            if unmatched and body['lists']:
                problems.append(f'{pdf.name}: results lists with no candidates: {[n[:50] for n in unmatched]}')
            stats['bodies'] += 1
        ListCandidate.objects.bulk_create(new_rows, batch_size=5000)
        stats['candidates'] = len(new_rows)
        stats['people_created'] = len(self.created)
        stats['people_labelled'] = sum(1 for pid in self.created
                                       if Person.objects.filter(id=pid).exclude(disambiguation='').exists())

        for p in problems:
            self.stdout.write(f'  ! {p}')
        self.stdout.write(f'{year}: ' + ', '.join(f'{k} {v}' for k, v in sorted(stats.items())))
