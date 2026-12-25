"""Merge Person rows that are the same human recorded under different names.

`normalize_persons` only merges rows whose normalized names match exactly, so
it can't see the commonest real-world split: DIP records a middle name in some
years and not others ("IVAN SINČIĆ" in 2014/2015, "IVAN VILIBOR SINČIĆ" from
2016 on). Those variants can't be merged automatically — plenty of genuinely
different people also differ by one middle token, so every merge here is a
curated, evidenced decision. `--suggest` finds the candidates; a human decides.

One class *is* safe by rule and so runs automatically: the same name written
with and without a hyphen ("GORAN BEUS RICHEMBERGH" / "GORAN BEUS-RICHEMBERGH").
normalize_person_name() keeps hyphens, so the two spellings are different keys,
and Croatian compound names differ by a hyphen alone — never two people.
"""
import re
from collections import defaultdict
from django.core.management.base import BaseCommand
from elections.person_review import reviewed
from django.db import transaction
from elections.importers.name_utils import normalize_person_name, parse_person_name
from elections.models import Candidacy, County, Municipality, ParliamentMember, Person

from .import_local_candidates import VIJECNIK
from .split_persons import LIST_BODIES, list_place, list_rows


# (canonical name, variant name, evidence). The canonical is the fuller name —
# it's the better display label and matches the more recent records.
KNOWN_ALIASES = [
    ('IVAN VILIBOR SINČIĆ', 'IVAN SINČIĆ',
     'Živi zid, VII. IJ in 2015/2016/2020; middle name absent from the 2014 '
     'presidential, 2014 EU and 2015 sabor files, present from 2016 on'),
    ('PREDRAG FRED MATIĆ', 'PREDRAG MATIĆ',
     'SDP, V. IJ in every sabor 2015-2024; "Fred" recorded from 2019 on'),
    ('NATALIA TAFRA BAZINA', 'NATALIA BAZINA',
     'PAMETNO lineage, X. IJ in 2015/2016/2020; surname extended by 2020'),
    ('TANJA VRBAT GRGIĆ', 'TANJA VRBAT',
     'SDP, in the Sabor continuously 2007-2016 — the 2007 roster as Vrbat, the '
     '2011 roster and the 2015/2016 candidate files (VIII. IJ) as Vrbat Grgić, '
     'never twice in one election; married surname appended'),
    ('SEAD BRACO HASANOVIĆ', 'SEAD HASANOVIĆ',
     'same minority sub-district 125 in 2007, 2011 and 2016, never twice in one '
     'election; the nickname "Braco" is recorded from 2011 on'),
    # Not a fuller name: the 2017 file put his occupation in the name column
    # ("ŽELJKO CICKAJ, upravni pravnik", as 2013 has ", iur.").
    ('ŽELJKO CICKAJ', 'ŽELJKO CICKAJ upravni pravnik',
     'mayoral candidate in 2013, 2017, 2021 and 2025, confirmed the same person'),
    # Same again: načelnik of Vrbje 2009-2025, the 2013 and 2017 files with
    # his occupation in the name column. (The 2015 ORaH Sabor candidate of the
    # name is someone else — split off in split_persons.)
    ('IGOR JURIŠIĆ', 'IGOR JURIŠIĆ UPR.PRAVNIK',
     'načelnik of Vrbje 2009-2025, confirmed the same person'),
    ('IGOR JURIŠIĆ', 'IGOR JURIŠIĆ up. pravnik',
     'načelnik of Vrbje 2009-2025, confirmed the same person'),
    ('DARKO BAN', 'DARKO BAN inž.građ',
     'načelnik candidate in Bedekovčina 2013-2025 (2017 with "inž.građ" in the '
     'name column), confirmed the same person'),
    # A typo, not a fuller name: the 2009 report prints the Pakrac runoff
    # candidate "HRUŠKA", round 1 and the 2013 results "HUŠKA" (same titles,
    # same race; set_local_nominators already pairs the two lists).
    ('DAVOR HUŠKA', 'DAVOR HRUŠKA',
     'gradonačelnik candidate of Pakrac 2009 (both rounds) and 2013'),
    # From the local nominators (set_local_nominators): the same načelnik /
    # gradonačelnik / župan race in different years, never both in one
    # election, under the same or a compatible nominating party; the name
    # differs by a married surname, a middle name or a nickname.
    ('ANITA CURIŠ KROK', 'ANITA KROK', 'načelnica candidate of Konjščina 2021 and 2025, SDP both times'),
    ('GLORIJA PALISKA BOLTERSTEIN', 'GLORIJA PALISKA', 'načelnica candidate of Raša 2013-2021, IDS each time'),
    ('IRENA MIKIĆ BREZINA', 'IRENA MIKIĆ', 'načelnica candidate of Trnava 2009-2025'),
    ('JOSIP ĆALETA CAR', 'JOSIP ČALETA', 'načelnik candidate of Bilice 2013-2021 (2013/2017 print Č for Ć)'),
    ('MARINA LOVRIĆ MERZEL', 'MARINA LOVRIĆ', 'SDP-led župan candidate of Sisačko-moslavačka 2009 and 2013'),
    ('MARINA STAŽIĆ PRANJIĆ', 'MARINA PRANJIĆ', 'načelnica candidate of Štitar 2017-2025, HDZ each time'),
    ('MLADENKA MIKULEC ŠIMUNEC', 'MLADENKA MIKULEC', 'načelnica candidate of Mače 2017-2025, SDP each time'),
    ('NATAŠA DELONGA POPARIĆ', 'NATAŠA POPARIĆ', 'SDP gradonačelnica candidate of Sinj 2009 and 2025'),
    ('VIŠESLAV JURE DOKOZA', 'VIŠESLAV DOKOZA', 'načelnik candidate of Starigrad 2013, 2021 and 2025'),
    ('VLATKA CRNIĆ FIKET', 'VLATKA CRNIĆ', 'HSS-SDP načelnica candidate of Desinić 2013, 2021 and 2025'),
    ('ŽELIMIR FRANULOVIĆ TRENTA', 'ŽELIMIR FRANULOVIĆ', 'SDP-led načelnik candidate of Blato 2009-2021'),
    ('ŽELJKO DŽOIĆ ROKA', 'ŽELJKO DŽOIĆ', 'gradonačelnik candidate of Županja 2013 and 2017 ("Roka" a nickname)'),
    # Not a fuller name: a degree in the name column, as Cickaj's.
    ('KREŠIMIR GOLUBIĆ', 'KREŠIMIR GOLUBIĆ MBA', 'gradonačelnik candidate of Ivanić-Grad 2017 and 2025'),
    # The shorter name is kept, as the data's owner asked ("Duje" a nickname).
    ('IVICA ANČIĆ', 'IVICA ANČIĆ DUJE',
     "confirmed by the data's owner; holder of the Nezavisna gradska lista in "
     'Split 2001 and, with "Duje", 2009'),
    # Likewise the shorter, and more recent, surname.
    ('IVANA SALOPEK', 'IVANA SALOPEK ŠUMONJA',
     "confirmed by the data's owner; SDP in Ogulin and the Karlovac county "
     'assembly, 2021 as Salopek Šumonja and 2025 as Salopek'),
    ('IVANA CVEK', 'IVANA CVEK VIDIĆ',
     "confirmed by the data's owner; HDZ in Gornji Kneginec, 2021 as Cvek "
     'Vidić and 2025 as Cvek'),
    ('LOVRO KARMELIĆ', 'LOVRO KARMELIĆ RADE',
     "confirmed by the data's owner; HDZ, first in a Bol ward in 1993 (V.) as "
     'Karmelić Rade and 1997 (III.) as Karmelić'),
    ('KATARINA PEOVIĆ', 'KATARINA PEOVIĆ VUKOVIĆ',
     "confirmed by the data's owner; Radnička fronta's leader, first on its "
     'list in the 2019 EP election as Peović Vuković, as Peović elsewhere'),
    ('JOSIP ZABORSKI', 'JOSIP MATA ZABORSKI',
     "confirmed by the data's owner; HDZ, first in a Karlovačka county assembly "
     'ward in 1993 (XIV.) with the middle name and a Karlovac council ward in 1997 (V.)'),
    ('IVAN MEDVIDOVIĆ', 'IVAN MEDVIDOVIĆ "KIĆO"',
     "confirmed by the data's owner; HDZ, first in an Imotski council ward in "
     '1993 (III.) with the nickname and 1997 (V.) without'),
    ('NIKŠA MATULIĆ', 'NIKŠA MATULIĆ BOBE',
     "confirmed by the data's owner; HDZ, first in a Postira council ward in "
     '1993 (VI.) with the nickname "Bobe" and 1997 (II.) without'),
    ('NIKOLA MILOVIĆ', 'NIKOLA MILOVIĆ COCO',
     "confirmed by the data's owner; SDSS, zamjenik gradonačelnika of Skradin "
     'in 2013 with the nickname "Coco" and in 2017, 2021 and 2025 without'),
    ('MILAN POLJAK', 'MILAN POLJAK BORIS',
     "confirmed by the data's owner; HSS in Bistra, a ward candidate in 1997 "
     '(II.) with the nickname "Boris" and the 2005 HSS-SDP-HNS list holder; '
     "the 1993 Ploče SDP candidate is split off in split_persons"),
    ('ANTUN KRUPA', 'ANTUN KRUPA BAJICA',
     "confirmed by the data's owner; HSS in Mikleuš, ward I in 1997 and the "
     'list holder in 2001 (with the nickname "Bajica"), 2005 and 2009'),
    ('MARKO JONJIĆ', 'MARKO JONJIĆ BILIN',
     "confirmed by the data's owner; Podbablje: the 2005 independent list "
     'holder and the HSP načelnik candidate of 2017 (with the nickname '
     '"Bilin"), HSP in the Sabor 2016 and 2024'),
    ('TOMISLAV MLADENOVIĆ', 'TOMISLAV -TOMICA MLADENOVIĆ',
     "confirmed by the data's owner; SDSS list holder in Popovac in 2001 "
     '(with the nickname "Tomica"), 2005 and 2009'),
    ('MATE MALJKOVIĆ', 'MATE MALJKOVIĆ MOTIKA',
     "confirmed by the data's owner; independent around Split and Kaštela: "
     'Vijeće općina 1990 (Kaštela, with the nickname "Motika"), Sabor 1992 '
     '(Split 2) and 1995 (XX.)'),
    ('VELIMIR ĆOSIĆ', 'VELIMIR BRACO COSIĆ',
     "confirmed by the data's owner; Imotski: HSS in ward VII in 1993, printed "
     '"Velimir Braco Cosić" (nickname, Ć missing), and the 2005 independent '
     'city list holder'),
    ('VINKO FABRIS', 'VINKO BRACO FABRIS',
     "confirmed by the data's owner; HDZ in Korčula council wards, VI. in 1993 "
     '(with the nickname "Braco") and III. in 1997'),
    ('MLADEN ILIJA KEŽIĆ', 'MLADEN KEŽIĆ',
     "confirmed by the data's owner; Selca (Brač): the SDP list holder of 2001 "
     'and the HNS-SDP načelnik candidate of 2009. The 2001 HSP list holder in '
     'Ploče is another man, split off again in split_persons'),
]


# Councillors who are the politician of the same name. `import_local_candidates`
# joins a council or assembly candidate to a politician only through a local
# race or list leadership in that place, so a politician who stood only on a
# list that year becomes a labelled councillor of the same name, which no
# KNOWN_ALIASES pair can reach (both names find the unlabelled row). Each
# entry: (name, the councillor's label, evidence); re-applied after a re-import.
KNOWN_COUNCILLORS = [
    ('KATARINA PEOVIĆ', 'vijećnik, Grad Zagreb',
     "confirmed by the data's owner (22 Dec 2026); Radnička fronta's leader, its "
     'Zagreb mayoral candidate and on its Zagreb list in 2021, on that list again in 2025'),
    ('MARKO JONJIĆ', 'vijećnik, Podbablje',
     "confirmed by the data's owner (25 Dec 2026); 5th on the HSP - Podbablje sutra "
     "list for Podbablje's council in 2021 and 2025, the HSP načelnik candidate of 2017"),
    ('ANTE KUJUNDŽIĆ', 'vijećnik, Splitsko-dalmatinska županija',
     "confirmed by the data's owner (25 Dec 2026); on Most's Splitsko-dalmatinska "
     'assembly list in 2021 as in 2025, when he also ran for župan'),
]


# Names where the un-hyphenated spelling is the real one, so it wins even when
# the hyphenated row carries more candidacies (the usual tie-break can't tell).
# Keyed by the de-hyphenated normalized name. Also used to rename a survivor
# that was already merged the other way, so this stays correct after a
# re-import recreates the hyphenated spelling.
PREFER_UNHYPHENATED = {
    'ILIRJANA CROATA MEDUR':
        '"Croata" is a middle name, not half a compound surname — the hyphen is '
        'clean_candidate_name() closing an "ILIRJANA- CROATA" split in the source file',
}


# The right diacritics of a name the sources spell two ways (č / ć), where no
# rule can tell which is right. Every row of that name is given this spelling
# on each run, so a re-import from the other source does not bring the wrong
# one back. Keyed by the spelling itself.
KNOWN_SPELLINGS = {
    'TONČI BUBLE': 'confirmed by the data\'s owner; the 2001/2005 reports print "TONĆI"',
    'SREĆKO BLAŽIČKO': 'confirmed by the data\'s owner; načelnik of Kumrovec, '
                       'printed "SREČKO" in lokalni 2005 and 2017',
}


EXEC_RACES = ('local_mayor', 'local_city_mayor', 'local_county_prefect')


def pair_key(short, long):
    """A merge candidate's key in the review file: both names, as printed."""
    return f'{short}|{long}'


def reviewed_aliases():
    """KNOWN_ALIASES rows for the pairs marked "same person" on the review
    page (review_persons, elections/person_review.json)."""
    out = []
    for key, d in sorted(reviewed()['merges'].items()):
        if d.get('decision') == 'same':
            short, long = key.split('|')
            keep, drop = long, short
            people = Command._find(short), Command._find(long)
            if all(people) and keeps_short(*people):
                keep, drop = short, long
            out.append((keep, drop, f"review page {d.get('date', '')}: {d.get('note') or 'same person'}"))
    return out


# Parts of a list's name that name no party.
NO_PARTY = {'NL', 'NEZAVISNA LISTA', 'NEZAVISNI'}


def _rows(person):
    return [*Candidacy.objects.filter(person=person)
            .select_related('electoral_list__election_round__election__election_type')
            .prefetch_related('electoral_list__parties'), *list_rows(person=person)]


def _parties(rows):
    """The parties behind a person's lists, by full name and abbreviation: a
    council list names them only in its own name ("X - KRATICA, Y - KRATICA")."""
    out = set()
    for row in rows:
        el = row.electoral_list
        for p in el.parties.all():
            out |= {p.name.upper(), (p.short_name or p.name).upper()}
        for part in re.split(r'[\n,]', el.name.upper()):
            if 'GRUPE BIRAČA' not in part:
                out |= {w.strip() for w in re.sub(r'^PREDLAGATELJI:', '', part.strip()).split(' - ')}
    return out - NO_PARTY - {''}


def one_woman(short, long):
    """Both names are a woman's, from one place and one party, and never in
    one election: the pairs the data owner's surname rule is about."""
    from webapp.women import name_gender
    if name_gender(short.first_name) != 'F' or name_gender(long.first_name) != 'F':
        return False
    places = [set(Command._list_places(p)) | set(Command._exec_races(p)) for p in (short, long)]
    return bool(places[0] & places[1]
                and not Command._elections(short) & Command._elections(long)
                and _parties(_rows(short)) & _parties(_rows(long)))


def keeps_short(short, long):
    """Whether a merge keeps the shorter name. The data owner's rule: a woman
    of one place and one party gets the surname she last stood under; every
    other merge keeps the longer name."""
    last = [max((year for _, year in Command._elections(p)), default=0) for p in (short, long)]
    return last[0] > last[1] and one_woman(short, long)


class Command(BaseCommand):
    help = 'Merge curated same-person name variants (middle names, added surnames)'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Report what would be merged without changing anything')
        parser.add_argument('--suggest', action='store_true',
                            help='List unmerged middle-name candidate pairs for review, then exit')

    def handle(self, *args, **options):
        if options['suggest']:
            self._suggest()
            return

        dry_run = options['dry_run']
        merged = self._merge_hyphen_variants(dry_run)
        merged += self._apply_spelling_preferences(dry_run)
        self._apply_known_spellings(dry_run)
        for canonical_name, variant_name, evidence in KNOWN_ALIASES + reviewed_aliases():
            canonical = self._find(canonical_name)
            variant = self._find(variant_name)
            if canonical is None or variant is None:
                # Already merged, or neither year is imported yet.
                self.stdout.write(f"  skip {variant_name} -> {canonical_name}: not both present")
                continue
            if canonical.pk == variant.pk:
                continue
            if not self._councillor_nearby(canonical, variant):
                self.stdout.write(f"  skip {variant_name} -> {canonical_name}: the councillor of that name "
                                  f"stands in another county")
                continue

            count = variant.candidacies.count()
            self.stdout.write(
                f"  {variant_name} (id={variant.pk}, {count} candidacies) "
                f"-> {canonical_name} (id={canonical.pk})\n     {evidence}"
            )
            if not dry_run:
                self._absorb(canonical, variant)
                self._unlabel_politician(canonical)
            merged += 1

        merged += self._merge_known_councillors(dry_run)

        action = 'Would merge' if dry_run else 'Merged'
        self.stdout.write(self.style.SUCCESS(f'{action} {merged} person alias(es)'))

    def _merge_known_councillors(self, dry_run):
        """Fold each KNOWN_COUNCILLORS councillor into the unlabelled row of
        its name."""
        merged = 0
        for name, label, evidence in KNOWN_COUNCILLORS:
            first, _, last = name.partition(' ')
            rows = Person.objects.filter(first_name=first, last_name=last)
            canonical = rows.filter(disambiguation='').first()
            variant = rows.filter(disambiguation=label).first()
            if canonical is None or variant is None:
                self.stdout.write(f"  skip {name} ({label}): not both present")
                continue
            self.stdout.write(f"  {name} ({label}, id={variant.pk}) -> {name} (id={canonical.pk})\n     {evidence}")
            if not dry_run:
                self._absorb(canonical, variant)
            merged += 1
        return merged

    def _apply_spelling_preferences(self, dry_run):
        """Drop an artifact hyphen from a PREFER_UNHYPHENATED name.

        The merge pass above only chooses between rows that both exist. Once
        one has already won with the hyphenated spelling, nothing else would
        ever correct it — so rename it here, or absorb it if the un-hyphenated
        row has since reappeared from a re-import.
        """
        fixed = 0
        for loose, evidence in PREFER_UNHYPHENATED.items():
            for person in Person.objects.filter(normalized_name__contains='-'):
                if (person.normalized_name or '').replace('-', ' ') != loose:
                    continue
                display = f'{person.first_name} {person.last_name}'.replace('-', ' ')
                target = Person.objects.filter(
                    normalized_name=loose, disambiguation=person.disambiguation).first()
                self.stdout.write(
                    f"  {person.normalized_name} (id={person.pk}) -> {display}"
                    f"\n     {evidence}"
                )
                if not dry_run:
                    if target:
                        self._absorb(target, person)
                    else:
                        person.first_name, person.last_name = parse_person_name(display)
                        person.normalized_name = normalize_person_name(display)
                        person.save(update_fields=[
                            'first_name', 'last_name', 'normalized_name'])
                fixed += 1
        return fixed

    def _apply_known_spellings(self, dry_run):
        """Give every row of a KNOWN_SPELLINGS name its confirmed diacritics."""
        for spelling, evidence in KNOWN_SPELLINGS.items():
            for person in Person.objects.filter(normalized_name=normalize_person_name(spelling)):
                if f'{person.first_name} {person.last_name}' == spelling:
                    continue
                self.stdout.write(f'  respell {person.first_name} {person.last_name} '
                                  f'(id={person.pk}) -> {spelling}\n     {evidence}')
                if not dry_run:
                    person.first_name, person.last_name = parse_person_name(spelling)
                    person.save(update_fields=['first_name', 'last_name'])

    @staticmethod
    def _absorb(canonical, variant):
        """Move everything hanging off `variant` onto `canonical`, then drop it.

        ParliamentMember is unique per (election, person), so a roster row for
        an election the canonical already sits in would collide — that is the
        same membership recorded twice and is simply dropped.
        """
        with transaction.atomic():
            variant.candidacies.update(person=canonical)
            variant.held_lists.update(person=canonical)
            variant.list_candidacies.update(person=canonical)
            taken = set(
                ParliamentMember.objects
                .filter(person=canonical).values_list('election_id', flat=True)
            )
            memberships = ParliamentMember.objects.filter(person=variant)
            memberships.filter(election_id__in=taken).delete()
            memberships.update(person=canonical)
            variant.delete()

    def _merge_hyphen_variants(self, dry_run):
        """Merge rows whose normalized names differ only by hyphens.

        Safe without curation, unlike the middle-name splits above: a hyphen
        never distinguishes two Croatian politicians. The row with more
        candidacies survives, so the merge repoints as little as possible and
        keeps the spelling the most source files actually use.
        """
        # Keyed on the label too: namesakes `split_persons` told apart share a
        # name by definition, and must not be merged back as a "variant".
        by_loose = defaultdict(list)
        for person in Person.objects.all():
            loose = (person.normalized_name or '').replace('-', ' ')
            by_loose[(loose, person.disambiguation)].append(person)

        merged = 0
        for (loose, _label), group in by_loose.items():
            if len(group) < 2:
                continue
            # Most candidacies first, so the merge repoints as little as
            # possible and keeps the spelling most source files use. On a tie
            # prefer the un-hyphenated form: a hyphen between two name tokens
            # is usually clean_candidate_name() closing a "BEUS- RICHEMBERGH"
            # split, not a character the person's name actually has.
            if loose in PREFER_UNHYPHENATED:
                # Curated: the un-hyphenated spelling is the person's real
                # name, so it survives however few candidacies it carries.
                group.sort(key=lambda q: (
                    '-' in (q.normalized_name or ''), -q.candidacies.count(), q.pk))
            else:
                group.sort(key=lambda q: (
                    -q.candidacies.count(), '-' in (q.normalized_name or ''), q.pk))
            canonical, variants = group[0], group[1:]
            for variant in variants:
                self.stdout.write(
                    f"  {variant.normalized_name} (id={variant.pk}, "
                    f"{variant.candidacies.count()} candidacies) -> "
                    f"{canonical.normalized_name} (id={canonical.pk})\n"
                    f"     hyphen spelling variant of the same name"
                )
                if not dry_run:
                    self._absorb(canonical, variant)
                merged += 1
        return merged

    @staticmethod
    def _find(full_name):
        """The unlabelled row of the name; failing that, its one councillor
        (`import_local_candidates` labels every council or assembly candidate
        it does not link to a politician "vijećnik, <place>"), so a merge
        decided on the review page holds after that import re-runs."""
        first, _, last = full_name.partition(' ')
        rows = Person.objects.filter(first_name=first, last_name=last)
        plain = rows.filter(disambiguation='').first()
        if plain:
            return plain
        councillors = list(rows.filter(disambiguation__startswith=VIJECNIK)[:2])
        return councillors[0] if len(councillors) == 1 else None

    @staticmethod
    def _local_counties(person_id):
        """Counties of the person's council or assembly lists, 2001-2009 list
        leaderships and local executive races."""
        from django.db import connection
        with connection.cursor() as c:
            c.execute("""
                select lc.county_id from elections_listcandidate lc where lc.person_id = %(p)s
                union select m.county_id from elections_listholder h
                    join elections_municipality m on m.id = h.municipality_id where h.person_id = %(p)s
                union select case when et.slug like '%%county_prefect' then ed.number else m.county_id end
                    from elections_candidacy c
                    join elections_electorallist el on el.id = c.electoral_list_id
                    join elections_electoraldistrict ed on ed.id = el.district_id
                    join elections_election e on e.id = ed.election_id
                    join elections_electiontype et on et.id = e.election_type_id
                    left join elections_municipality m on m.id = ed.number
                    where c.person_id = %(p)s and et.slug = any(%(exec)s)""", {'p': person_id, 'exec': list(EXEC_RACES)})
            return {r[0] for r in c.fetchall() if r[0]}

    @classmethod
    def _councillor_nearby(cls, canonical, variant):
        """A councillor picked by _find joins the other person only where the
        two have a local record in one county (or the other has none). Once a
        decided pair is merged, _find falls back to a councillor of the gone
        name, who may be someone else: Katarina Jukić, HSLS in Nova Rača 2021,
        is not Katarina Jukić Jakopič of Pula."""
        for a, b in ((canonical, variant), (variant, canonical)):
            if a.disambiguation.startswith(VIJECNIK):
                other = cls._local_counties(b.pk)
                if other and not (cls._local_counties(a.pk) & other):
                    return False
        return True

    @staticmethod
    def _unlabel_politician(person):
        """A councillor merged with a politician is that politician: drop the
        label. _find picks a councillor only where no unlabelled row has the
        name, so the label is free to drop."""
        if person.disambiguation.startswith(VIJECNIK) and (
                person.candidacies.exists() or person.held_lists.exists()
                or ParliamentMember.objects.filter(person=person).exists()):
            person.disambiguation = ''
            person.save(update_fields=['disambiguation'])

    def _suggest(self):
        rows = self.candidate_pairs()
        for short, long, overlap, same_race, races, same_place in rows:
            self.stdout.write(
                f"\n  {self._name(short)} {sorted(self._elections(short))}"
                f"\n  {self._name(long)} {sorted(self._elections(long))}"
                f"\n     same election as both: {overlap or 'none'}"
                f"{'  <- likely DIFFERENT people' if overlap else ''}"
                + (f"\n     same local executive race: {', '.join(races[k] for k in same_race)}"
                   f"{'  <- likely the SAME person' if not overlap else ''}" if same_race else '')
                + (f"\n     same council or assembly place: {', '.join(same_place)}" if same_place else '')
            )
        self.stdout.write(f"\n{len(rows)} candidate pair(s) needing review "
                          f"(decide them on the review page: manage.py review_persons)")

    @classmethod
    def candidate_pairs(cls):
        """Find persons differing only by an extra name token.

        Two shapes, both real in DIP data and neither reducible to a rule:
          inserted/prepended — MARIJA VUKOVIĆ / MARIJA BRAJDIĆ VUKOVIĆ, where
            the first and last tokens are unchanged;
          appended — TANJA VRBAT / TANJA VRBAT GRGIĆ, the ordinary Croatian
            married-name pattern, where the *last* token changes and only the
            leading pair is stable.
        Indexing on (first, last) alone sees the first shape and is blind to
        the second, so both keys are built.

        A pair appearing in the same election type and year is almost certainly
        two different people — nobody stands twice in one election — so that is
        flagged as the strongest disqualifier. Council and assembly lists count
        there too, and one town's or county's lists and executive races holding
        both names is evidence for one person, weaker than the same race.
        """
        decided = reviewed()['merges']
        known = {v for _, v, _ in KNOWN_ALIASES} | {c for c, _, _ in KNOWN_ALIASES}
        by_ends = defaultdict(list)
        by_head = defaultdict(list)
        # Labelled rows are curated splits (split_persons); a merge only finds
        # unlabelled ones, so suggesting a labelled row would merge another.
        for person in Person.objects.filter(disambiguation=''):
            tokens = (person.normalized_name or '').split()
            if len(tokens) >= 2:
                by_ends[(tokens[0], tokens[-1])].append((person, tokens))
                by_head[(tokens[0], tokens[1])].append((person, tokens))

        pairs = {}
        for index in (by_ends, by_head):
            for group in index.values():
                shorts = [p for p, t in group if len(t) == 2]
                longs = [p for p, t in group if len(t) > 2]
                for short in shorts:
                    for long in longs:
                        if cls._name(short) in known and cls._name(long) in known:
                            continue
                        # Decided on the review page (either way): not asked again.
                        if pair_key(cls._name(short), cls._name(long)) in decided:
                            continue
                        pairs[(short.pk, long.pk)] = (short, long)

        # The local nominators' evidence: the same načelnik / gradonačelnik /
        # župan race in different years is the strongest sign of one person.
        rows = []
        for short, long in pairs.values():
            overlap = sorted(cls._elections(short) & cls._elections(long))
            races = cls._exec_races(short) | cls._exec_races(long)
            same_race = sorted(set(cls._exec_races(short)) & set(cls._exec_races(long)))
            places, others = cls._list_places(short), cls._list_places(long)
            # At least one side of a shared place is a list; two executive
            # races there are `same_race` already.
            shared = ((set(places) & (set(others) | set(cls._exec_races(long))))
                      | (set(others) & set(cls._exec_races(short))))
            same_place = sorted({**places, **others}[k] for k in shared)
            rows.append((short, long, overlap, same_race, races, same_place))
        rows.sort(key=lambda r: (bool(r[2]), not r[3], not r[5], r[0].normalized_name))
        return rows

    @staticmethod
    def _name(person):
        return f'{person.first_name} {person.last_name}'.strip()

    @staticmethod
    def _exec_races(person):
        """{(office kind, place pk): label} of the person's načelnik /
        gradonačelnik / župan races (the district number is the municipality's
        or the county's pk), with the nominating parties in the label."""
        out = {}
        for c in (person.candidacies
                  .filter(electoral_list__election_round__election__election_type__slug__in=EXEC_RACES)
                  .select_related('electoral_list__district', 'electoral_list__election_round__election__election_type')
                  .prefetch_related('electoral_list__parties')):
            el = c.electoral_list
            slug = el.election_round.election.election_type.slug
            if not el.district:
                continue
            county = slug == 'local_county_prefect'
            key = ('c' if county else 'm', el.district.number)
            place = (County if county else Municipality).objects.filter(pk=el.district.number).values_list('name', flat=True).first()
            parties = ', '.join(sorted(p.short_name or p.name for p in el.parties.all()))
            out.setdefault(key, f"{place or el.district.number}{f' [{parties}]' if parties else ''}")
        return out

    @staticmethod
    def _list_places(person):
        """{(kind, place pk): label} of the towns and counties whose council or
        assembly lists hold the person, keyed as `_exec_races` keys a race."""
        out = {}
        for row in list_rows(person=person):
            place = list_place(row)
            county = isinstance(place, County)
            out[('c' if county else 'm', place.pk)] = f"{place.name} ({'assembly' if county else 'council'})"
        return out

    @staticmethod
    def _elections(person):
        """Every election this person appears in: candidacy, Sabor roster, or
        council or assembly list (a city's and a municipality's council are one
        kind: nobody stands for two).

        Rosters count: a pre-2015 Sabor member has no candidacy at all, so
        without them two roster-only names would both look election-less and
        the "same election as both" disqualifier — the strongest signal that a
        pair is two people — would never fire.
        """
        rosters = {
            (m.election.election_type.slug, m.election.year)
            for m in ParliamentMember.objects.filter(person=person).select_related(
                'election__election_type')
        }
        lists = {
            (LIST_BODIES[row.electoral_list.election_round.election.election_type.slug],
             row.electoral_list.election_round.election.year)
            for row in list_rows(person=person)
        }
        return rosters | lists | {
            (c.electoral_list.election_round.election.election_type.slug,
             c.electoral_list.election_round.election.year)
            for c in Candidacy.objects.filter(person=person).select_related(
                'electoral_list__election_round__election__election_type')
        }
