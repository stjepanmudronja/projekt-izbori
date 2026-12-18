from django.db import models


class Person(models.Model):
    first_name = models.CharField(max_length=200)
    last_name = models.CharField(max_length=200)
    normalized_name = models.CharField(max_length=400, db_index=True)
    # Tells apart two people who share a name ("Split, 1990."). Blank for the
    # catch-all row every import matches by name; a labelled row is one that
    # `split_persons` carved off it, and importers never match it by name.
    disambiguation = models.CharField(max_length=120, blank=True, default='')

    class Meta:
        indexes = [
            models.Index(fields=['last_name', 'first_name']),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Party(models.Model):
    name = models.CharField(max_length=500, unique=True)
    short_name = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name_plural = 'parties'

    def __str__(self):
        return self.short_name or self.name


class ElectoralList(models.Model):
    election_round = models.ForeignKey(
        'ElectionRound', on_delete=models.CASCADE, related_name='electoral_lists'
    )
    district = models.ForeignKey(
        'ElectoralDistrict', on_delete=models.CASCADE, null=True, blank=True, related_name='electoral_lists'
    )
    name = models.CharField(max_length=1000)
    parties = models.ManyToManyField(Party, blank=True, related_name='electoral_lists')

    class Meta:
        indexes = [
            models.Index(fields=['election_round', 'district']),
        ]

    def __str__(self):
        return self.name[:100]


class Candidacy(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name='candidacies')
    electoral_list = models.ForeignKey(ElectoralList, on_delete=models.CASCADE, related_name='candidacies')
    position_on_list = models.IntegerField()
    # The candidate's place of residence as the result printed it. Only the
    # 1990 report gives one ("IVAN TORMAŠ, BELI MANASTIR"); blank elsewhere.
    residence = models.CharField(max_length=100, blank=True, default='')

    class Meta:
        verbose_name_plural = 'candidacies'
        unique_together = ['electoral_list', 'position_on_list']

    def __str__(self):
        return f"{self.person} - #{self.position_on_list} on {self.electoral_list}"


class ListHolder(models.Model):
    """The nositelj liste a council list was led by in one municipality.

    Before 2009 mayors, načelnici and župani were chosen by the newly elected
    body, not by voters, so for those years the leader of the list with the
    most votes is the nearest thing the result records — not who took office.
    Council lists are shared by name across municipalities (one "HDZ" list
    per round), each with a different leader in each, hence a row per
    (list, municipality) rather than a field on the list. Seeded from DIP's
    2001, 2005 and 2009 reports, which print a "Nositelj liste" for every list.
    `person` is protected: a command merging or deleting people must move
    these rows as it moves candidacies.
    """
    electoral_list = models.ForeignKey(ElectoralList, on_delete=models.CASCADE, related_name='holders')
    municipality = models.ForeignKey('Municipality', on_delete=models.CASCADE, related_name='list_holders')
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name='held_lists')
    printed_name = models.CharField(max_length=300)

    class Meta:
        unique_together = ['electoral_list', 'municipality']

    def __str__(self):
        return f"{self.person} - nositelj {self.electoral_list} ({self.municipality})"


class ListCandidate(models.Model):
    """A candidate on a council or county assembly list, 2021 and 2025.

    The results files name only the lists; DIP's archive publishes each
    body's "Zbirna lista pravovaljanih kandidacijskih lista" with every
    list's candidates in order (`tools/fetch_local_candidates.py`,
    `import_local_candidates`). Like ListHolder, a row is scoped to its place,
    because council lists are shared by name across municipalities: a town
    council's candidate has its `municipality`; a county assembly's has only
    its `county`. Candidates have no personal vote. `person` is protected:
    merging or deleting people must move these rows as it moves candidacies.
    """
    electoral_list = models.ForeignKey(ElectoralList, on_delete=models.CASCADE, related_name='list_candidates')
    municipality = models.ForeignKey('Municipality', on_delete=models.CASCADE, null=True, blank=True,
                                     related_name='list_candidates')
    county = models.ForeignKey('County', on_delete=models.CASCADE, related_name='list_candidates')
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name='list_candidacies')
    position = models.IntegerField()
    holder = models.BooleanField(default=False)
    printed_name = models.CharField(max_length=300)

    class Meta:
        unique_together = ['electoral_list', 'county', 'municipality', 'position']
        indexes = [models.Index(fields=['person'])]

    def __str__(self):
        return f"{self.position}. {self.person} ({self.electoral_list})"


class RegisteredParty(models.Model):
    """A party in the official Registar političkih stranaka (Ministarstvo
    pravosuđa, uprave i digitalne transformacije), published daily as open
    data on data.gov.hr and loaded by `import_party_register`. Kept apart from
    `Party`: parties in list results live inside ElectoralList names, and the
    Stranke page links the two by name, abbreviation and the years the party
    existed (webapp/parties.py `_party_links`). `Party` and
    `ElectoralList.parties` hold only who nominated each executive candidate
    (načelnik, gradonačelnik, župan, 2009-2025), whose list is named for the
    candidate: filled by `set_local_nominators`, one row per printed name."""
    registry_number = models.IntegerField(unique=True)
    name = models.CharField(max_length=500)
    short_name = models.CharField(max_length=200, blank=True)
    oib = models.CharField(max_length=11, blank=True)
    seat = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=20)            # AKTIVAN / PRESTANAK
    registered_on = models.DateField(null=True, blank=True)
    status_on = models.DateField(null=True, blank=True)  # for PRESTANAK: when it ceased

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.short_name or self.registry_number})"


class ElectedMandate(models.Model):
    """A candidacy that actually took a seat/mandate.

    Recorded explicitly for outcomes that can't be derived from vote totals —
    e.g. EU MEPs who were seated only after higher-placed candidates ceded
    their seat (dual office). `group` optionally holds extra context such as
    the European Parliament political group.
    """
    candidacy = models.OneToOneField(
        Candidacy, on_delete=models.CASCADE, related_name='elected_mandate'
    )
    group = models.CharField(max_length=120, blank=True)

    def __str__(self):
        return f"Mandate: {self.candidacy.person}"


class ParliamentMember(models.Model):
    """A person who held a Sabor seat in the convocation elected at `election`.

    Complements ElectedMandate, which hangs off a Candidacy and so only works
    where DIP published candidate names. Before preferential voting (2015) it
    published list totals only for districts I-XI, so no Candidacy exists for
    the 2007/2011 MPs and there is nothing for an ElectedMandate to point at.
    This table also carries mid-term replacements, who never appear in the
    election-day result at all — hence a roster per convocation rather than a
    flag on the election result.

    `party` holds the full "<NAME> - <ABBR>" form the results pages show, not a
    Party FK: the roster names the party a member sat for, which need not be
    one of the ElectoralList names they were elected on (a coalition list
    returns members of several parties). `set_sabor_members` expands the
    abbreviation its rosters are written with. It is blank where the published
    roster records no affiliation, as for the 2003 saziv.
    `candidacy` is filled in where the person does have one (district XII).
    """
    election = models.ForeignKey(
        'Election', on_delete=models.CASCADE, related_name='parliament_members'
    )
    person = models.ForeignKey(
        Person, on_delete=models.CASCADE, related_name='parliament_memberships'
    )
    party = models.CharField(max_length=200, blank=True)
    minority = models.BooleanField(
        default=False, help_text='Elected in district XII (nacionalne manjine)'
    )
    note = models.CharField(
        max_length=300, blank=True,
        help_text='Mandate start/end, reactivation after mirovanje, etc.'
    )
    candidacy = models.ForeignKey(
        Candidacy, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='parliament_members'
    )
    district = models.ForeignKey(
        'ElectoralDistrict', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='parliament_members',
        help_text='Electoral district the member was elected in, where the '
                  'published roster says. Null when it does not.'
    )

    class Meta:
        unique_together = ['election', 'person']
        ordering = ['person__last_name', 'person__first_name']
        indexes = [
            models.Index(fields=['election']),
        ]

    def __str__(self):
        return f"{self.person} ({self.party}) — {self.election}"
