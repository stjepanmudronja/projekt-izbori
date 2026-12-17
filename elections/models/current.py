"""The Sabor as it stands today, read from sabor.hr (`sync_sabor`).

Everything else in this app is an election result, fixed once published.
These tables are not: MPs go dormant when they join the government, are
replaced, resign, and change club or party between elections. `sync_sabor`
re-reads the Sabor's own pages for the current saziv (weekly, see
tools/sync_sabor_weekly.sh), updates one `SaborMember` row per MP and writes a
`SaborChange` for every field that moved since the last run, so the site can
show who switched and when we first saw it.
"""
from django.db import models

from .participants import Person


class SaborSync(models.Model):
    """One run of `sync_sabor`: when, whether it finished, what it found."""
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    saziv = models.PositiveSmallIntegerField(default=11)
    members = models.PositiveIntegerField(default=0)
    changes = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"sync {self.started_at:%Y-%m-%d %H:%M} ({'ok' if self.ok else 'failed'})"


class SaborMember(models.Model):
    """An MP of the current saziv as sabor.hr shows them at the last sync.

    Keyed by sabor.hr's own page slug (`ackar-kresimir-11-saziv`). Includes
    MPs whose mandate is dormant (`mirovanje`, usually because they serve in
    the government) or has ended, since the Sabor lists them under the saziv
    too; only `aktivan` ones sit and vote.
    """
    ACTIVE, DORMANT, ENDED = 'aktivan', 'mirovanje', 'zavrsen'
    STATUS_CHOICES = [(ACTIVE, 'Aktivan'), (DORMANT, 'U mirovanju'), (ENDED, 'Završen')]

    slug = models.CharField(max_length=200, unique=True)
    saziv = models.PositiveSmallIntegerField(default=11)
    first_name = models.CharField(max_length=200)
    last_name = models.CharField(max_length=200)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES)
    party_abbr = models.CharField(max_length=60, blank=True)
    party = models.CharField(max_length=300, blank=True, help_text='Stranačka pripadnost as sabor.hr prints it; blank = independent')
    club = models.CharField(max_length=300, blank=True, help_text='Klub zastupnika; blank = in no club')
    previous_clubs = models.JSONField(default=list, blank=True)
    elected_list = models.CharField(max_length=600, blank=True)
    district = models.CharField(max_length=100, blank=True)
    minority = models.CharField(max_length=200, blank=True)
    mandate_start = models.DateField(null=True, blank=True)
    mandate_end = models.DateField(null=True, blank=True)
    mandate_changes = models.TextField(blank=True, help_text='"Promjene tijekom zastupničkog mandata" (dormancy, replacements)')
    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True, blank=True, related_name='sabor_now')
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()

    class Meta:
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.party_abbr or 'nez.'}, {self.status})"


class SaborChange(models.Model):
    """A field of a SaborMember that differed from the previous sync.

    `field` is 'status', 'party', 'club' or 'new' (an MP not seen before:
    usually a replacement taking a seat). The date is when we first saw the
    change, not when it happened; the Sabor's pages carry no dates for club
    or party moves.
    """
    sync = models.ForeignKey(SaborSync, on_delete=models.CASCADE, related_name='change_rows')
    member = models.ForeignKey(SaborMember, on_delete=models.CASCADE, related_name='changes')
    field = models.CharField(max_length=20)
    old = models.CharField(max_length=600, blank=True)
    new = models.CharField(max_length=600, blank=True)

    class Meta:
        ordering = ['-sync__started_at', 'member__last_name']

    def __str__(self):
        return f"{self.member}: {self.field} {self.old!r} -> {self.new!r}"
