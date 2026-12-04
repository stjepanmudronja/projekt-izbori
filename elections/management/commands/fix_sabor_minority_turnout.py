"""Store district XII's minority-ballot voters on the Sabor turnout rows
(2003-2024), in TurnoutData's `minority_*` fields.

A voter of a national minority votes either their district's general ballot
or the minority ballot of district XII. DIP's published turnout — the general
files, the rows' own fields — counts only the first, so a town with many
minority voters looks almost empty (Markušica 2024: 19 ballots cast beside
245 minority votes). The importers now store the second beside it
(`_add_minority_turnout` in sabor.py, `_store_minority_turnout` in
sabor_legacy.py for 2003-2011); this fills it in for the elections imported
before, without a re-import.

It re-reads a year's files through the importer, turnout only: lists,
persons, candidacies and results are not touched, so person merges and splits
stay as they are, and DIP's own figures are left exactly as stored. It first
checks that the general figures it reads are the stored ones (so it found the
right station rows); a few stations' results sit on another row of their
town since a station merge, and are matched by town, number and identical
figures. It never creates a county, town or station, and writes absolute
figures, so a second run changes nothing.

    python manage.py fix_sabor_minority_turnout              # report, every year
    python manage.py fix_sabor_minority_turnout --apply      # write
    python manage.py fix_sabor_minority_turnout --year 2024 --apply
"""
from types import SimpleNamespace

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from elections.importers.base import write_minority_district_totals
from elections.importers.sabor import SaborImporter
from elections.importers.sabor_2003 import Sabor2003Importer
from elections.importers.sabor_legacy import SaborLegacyImporter
from elections.models import County, Election, Municipality, PollingStation, TurnoutData

YEARS = (2003, 2007, 2011, 2015, 2016, 2020, 2024)
GENERAL = ('registered_voters', 'ballots_cast', 'valid_ballots', 'invalid_ballots')
MINORITY = ('minority_registered', 'minority_cast', 'minority_valid', 'minority_invalid')


class _Rollback(Exception):
    pass


class TurnoutOnlyMixin:
    """A Sabor importer reading turnout only; everything else is a stand-in."""

    def __init__(self, year, round_, stdout):
        super().__init__(year=year, stdout=stdout)
        self._round = round_

    def get_or_create_election_type(self, *a, **kw):
        return SimpleNamespace(id=None)

    def get_or_create_election(self, *a, **kw):
        return self._round.election

    def get_or_create_round(self, *a, **kw):
        return self._round

    def get_or_create_district(self, election, number, name):
        return SimpleNamespace(id=None, number=number, name=name)

    def get_or_create_electoral_list(self, election_round, name, district=None):
        return SimpleNamespace(id=None, name=name, election_round_id=election_round.id)

    def get_or_create_person(self, full_name):
        return SimpleNamespace(id=None)

    def get_or_create_candidacy(self, person, electoral_list, position):
        return SimpleNamespace(id=None)

    def create_list_result(self, *a, **kw):
        pass

    def create_candidate_result(self, *a, **kw):
        pass

    def flush_all(self):
        pass                                     # the command writes, or not

    def save_minority_district_totals(self, election, totals, separate):
        pass                                     # read off minority_district_totals


def turnout_only(year):
    """The turnout-only reader for a year's importer."""
    base = Sabor2003Importer if year in Sabor2003Importer.YEARS else \
        SaborLegacyImporter if year in SaborLegacyImporter.YEARS else SaborImporter
    return type(f'TurnoutOnly{base.__name__}', (TurnoutOnlyMixin, base), {})


class Command(BaseCommand):
    help = "Store district XII's minority-ballot voters on the Sabor turnout rows (2003-2024)"

    def add_arguments(self, parser):
        parser.add_argument('--year', type=int, choices=YEARS)
        parser.add_argument('--apply', action='store_true', help='Write the minority figures')

    def handle(self, *args, year=None, apply=False, **options):
        for y in ([year] if year else YEARS):
            self._year(y, apply)

    def _read(self, year, round_):
        """(general, minority, places): per station the general files'
        figures and the minority file's, read in a transaction that is rolled
        back, and the (municipality id, number) of the stand-in stations the
        reading had to create (a station merged since)."""
        top = PollingStation.objects.order_by('-id').values_list('id', flat=True).first() or 0
        counties, munis = County.objects.count(), Municipality.objects.count()
        try:
            with transaction.atomic():
                imp = turnout_only(year)(year, round_, self.stdout)
                imp.log = lambda msg: self.stdout.write(f'    {msg}') if msg.startswith('District 12 turnout') else None
                imp.run()
                general = {sid: tuple(getattr(t, f) for f in GENERAL) for (_r, sid), t in imp._turnout_buffer.items()}
                minority = {sid: tuple(getattr(t, f) for f in MINORITY) for (_r, sid), t in imp._turnout_buffer.items()}
                if (County.objects.count(), Municipality.objects.count()) != (counties, munis):
                    raise CommandError(f'{year}: the files name a county or town not stored; not touched')
                new = {p.id: (p.municipality_id, p.number) for p in PollingStation.objects.filter(id__gt=top)}
                self._districts = getattr(imp, 'minority_district_totals', ({}, False))
                raise _Rollback
        except _Rollback:
            pass
        return general, minority, new

    def _year(self, year, apply):
        election = Election.objects.filter(election_type__slug='sabor', year=year).first()
        if not election:
            self.stdout.write(f'{year}: not imported, skipped')
            return
        round_ = election.rounds.get(round_number=1)
        rows = {t.polling_station_id: t for t in TurnoutData.objects.filter(election_round=round_)
                .select_related('polling_station')}
        stored = {sid: tuple(getattr(t, f) for f in GENERAL) for sid, t in rows.items()}
        general, minority, new = self._read(year, round_)

        # A source station is its own row when that row holds its general
        # figures; otherwise (a stand-in, or a place whose results a station
        # merge left on another row) the one unclaimed row of its town and
        # number that holds them.
        target = {sid: sid for sid in general if sid not in new and stored.get(sid) == general[sid]}
        taken = set(target.values())
        unmatched = []
        for sid in general:
            if sid in target:
                continue
            if sid in new:
                mid, number = new[sid]
            else:
                ps = PollingStation.objects.only('municipality_id', 'number').get(id=sid)
                mid, number = ps.municipality_id, ps.number
            hits = [x for x, t in rows.items() if x not in taken and t.polling_station.municipality_id == mid
                    and t.polling_station.number == number and stored[x] == general[sid]]
            if len(hits) == 1:
                target[sid] = hits[0]
                taken.add(hits[0])
            else:
                unmatched.append(sid)
        if len(unmatched) > len(general) // 100:
            raise CommandError(f'{year}: {len(unmatched)} of {len(general)} stations not found '
                               f'(e.g. station {unmatched[0]}); not touched')

        # Each minority's own figures, on its district XII row.
        totals, separate = self._districts
        if apply:
            write_minority_district_totals(election, totals, separate)
        self.stdout.write('    per minority (ballots): ' + ', '.join(f'{n}: {t[1]:,}' for n, t in sorted(totals.items())))

        now = lambda x: tuple(getattr(rows[x], f) for f in MINORITY)
        changed = {x: minority[sid] for sid, x in target.items() if now(x) != minority[sid]}
        total = lambda i: sum(minority[sid][i] for sid in target)
        reg = sum(v[0] for v in stored.values())
        cast = sum(v[1] for v in stored.values())
        note = f'; {len(unmatched)} stations matched no single stored row, left out' if unmatched else ''
        self.stdout.write(
            f'{year}: {sum(1 for sid in target if minority[sid][1])} stations with minority voters, '
            f'{total(1):,} ballots, {total(0):,} on a separate roll; with them turnout '
            f'{cast / reg * 100:.2f} % -> {(cast + total(1)) / (reg + total(0)) * 100:.2f} % '
            f'(DIP: {cast:,} / {reg:,} kept){note}')
        if not changed:
            self.stdout.write(self.style.SUCCESS(f'{year}: already stored'))
            return
        if not apply:
            self.stdout.write(f'{year}: {len(changed)} rows to write (--apply)')
            return
        with transaction.atomic():
            for x, v in changed.items():
                for f, value in zip(MINORITY, v):
                    setattr(rows[x], f, value)
            TurnoutData.objects.bulk_update([rows[x] for x in changed], list(MINORITY), batch_size=1000)
        self.stdout.write(self.style.SUCCESS(f'{year}: {len(changed)} rows written'))
