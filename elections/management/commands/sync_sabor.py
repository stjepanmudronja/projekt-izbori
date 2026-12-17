"""Refresh the current Sabor from sabor.hr and record what changed.

    python manage.py sync_sabor            # read the site, update, log changes
    python manage.py sync_sabor --dry-run  # read and report, write nothing

Runs weekly from tools/sync_sabor_weekly.sh (launchd). ~2 minutes: one page
per MP. Each run is a SaborSync row; every changed status, party or club is a
SaborChange row dated to the run that first saw it (the Sabor publishes no
dates for club or party moves). The first run records no changes, only the
roster: its "Prethodni klubovi" lists still show earlier switches.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from elections.importers.name_utils import normalize_person_name
from elections.models import Person, SaborChange, SaborMember, SaborSync
from elections.sabor_current import read_sabor

TRACKED = ['status', 'party', 'club']
FIELDS = ['saziv', 'first_name', 'last_name', 'status', 'party_abbr', 'party', 'club', 'previous_clubs',
          'elected_list', 'district', 'minority', 'mandate_start', 'mandate_end', 'mandate_changes']


def find_person(first, last):
    """The Person this MP is, by name; a namesake with a Sabor 2024 candidacy wins."""
    rows = list(Person.objects.filter(normalized_name=normalize_person_name(f'{first} {last}'),
                                      disambiguation=''))
    if len(rows) <= 1:
        return rows[0] if rows else None
    sabor = [p for p in rows if p.candidacies.filter(
        electoral_list__election_round__election__election_type__slug='sabor',
        electoral_list__election_round__election__year=2024).exists()]
    return sabor[0] if len(sabor) == 1 else None


class Command(BaseCommand):
    help = 'Read the current Sabor (MPs, parties, clubs, mandate status) from sabor.hr'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        sync = None if opts['dry_run'] else SaborSync.objects.create()
        try:
            members = read_sabor(log=self.stdout.write)
        except Exception as e:
            if sync:
                sync.error = f'{type(e).__name__}: {e}'
                sync.finished_at = timezone.now()
                sync.save()
            raise
        first_run = not SaborMember.objects.exists()
        changes = []
        with transaction.atomic():
            now = timezone.now()
            for mp in members:
                row = SaborMember.objects.filter(slug=mp['slug']).first()
                if row is None:
                    if not first_run:
                        changes.append((mp, 'new', '', mp['status']))
                    if opts['dry_run']:
                        continue
                    row = SaborMember(slug=mp['slug'], last_seen=now)
                else:
                    for f in TRACKED:
                        if (getattr(row, f) or '') != (mp[f] or ''):
                            changes.append((mp, f, getattr(row, f) or '', mp[f] or ''))
                if opts['dry_run']:
                    continue
                for f in FIELDS:
                    setattr(row, f, mp[f])
                row.last_seen = now
                if row.person_id is None:
                    row.person = find_person(mp['first_name'], mp['last_name'])
                row.save()
                for m, field, old, new in changes:
                    if m is mp:
                        SaborChange.objects.create(sync=sync, member=row, field=field, old=old, new=new)
            if sync:
                sync.ok, sync.members, sync.changes, sync.finished_at = True, len(members), len(changes), timezone.now()
                sync.save()
        for mp, field, old, new in changes:
            self.stdout.write(f"  {mp['first_name']} {mp['last_name']}: {field} {old!r} -> {new!r}")
        by = {}
        for mp in members:
            by[mp['status']] = by.get(mp['status'], 0) + 1
        linked = SaborMember.objects.filter(person__isnull=False).count()
        self.stdout.write(self.style.SUCCESS(
            f"{len(members)} MPs ({', '.join(f'{k} {v}' for k, v in sorted(by.items()))}), "
            f"{len(changes)} changes{' (dry run)' if opts['dry_run'] else ''}; {linked} linked to a politician"))
