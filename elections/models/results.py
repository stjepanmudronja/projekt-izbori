from django.db import models


class TurnoutData(models.Model):
    election_round = models.ForeignKey(
        'ElectionRound', on_delete=models.CASCADE, related_name='turnout_data'
    )
    polling_station = models.ForeignKey(
        'PollingStation', on_delete=models.CASCADE, related_name='turnout_data'
    )
    registered_voters = models.IntegerField(default=0)
    ballots_cast = models.IntegerField(default=0)
    valid_ballots = models.IntegerField(default=0)
    invalid_ballots = models.IntegerField(default=0)
    # Sabor 2015-2024: the station's voters on the minority ballot (district
    # XII), whom DIP's general figures above leave out — a minority voter
    # votes one ballot or the other. The figures above stay DIP's published
    # ones; town and station views add these (see sabor.py _add_minority_turnout).
    # `minority_registered` is set only where the minority roll is printed apart
    # from the general one (2015, 2016).
    minority_registered = models.IntegerField(default=0)
    minority_cast = models.IntegerField(default=0)
    minority_valid = models.IntegerField(default=0)
    minority_invalid = models.IntegerField(default=0)

    class Meta:
        verbose_name_plural = 'turnout data'
        unique_together = ['election_round', 'polling_station']

    def __str__(self):
        return f"Turnout: {self.polling_station} ({self.election_round})"


class ListResult(models.Model):
    electoral_list = models.ForeignKey(
        'ElectoralList', on_delete=models.CASCADE, related_name='results'
    )
    polling_station = models.ForeignKey(
        'PollingStation', on_delete=models.CASCADE, related_name='list_results'
    )
    votes = models.IntegerField(default=0)

    class Meta:
        unique_together = ['electoral_list', 'polling_station']

    def __str__(self):
        return f"{self.electoral_list}: {self.votes} votes at {self.polling_station}"


class CandidateResult(models.Model):
    candidacy = models.ForeignKey(
        'Candidacy', on_delete=models.CASCADE, related_name='results'
    )
    polling_station = models.ForeignKey(
        'PollingStation', on_delete=models.CASCADE, related_name='candidate_results'
    )
    votes = models.IntegerField(default=0)

    class Meta:
        unique_together = ['candidacy', 'polling_station']

    def __str__(self):
        return f"{self.candidacy.person}: {self.votes} votes at {self.polling_station}"
