# Schema and polling dates

Django models (`elections/models/`) and every polling date in the database.

## Models

Models split into 4 modules under `elections/models/`:
- **geography.py** — County (23), Municipality (638), PollingStation (9416). County rows are keyed by a 2-char `code`: `01`–`21` are the real counties (`21` = Grad Zagreb), `00` = **inozemstvo** (diaspora, whose "municipalities" are countries), and `99` = `REPUBLIKA HRVATSKA (sažetak)`, a national-summary pseudo-county. Note the diaspora's primary key happens to be **id 22** — older notes calling it "county 22" mean the id, not the code.
- **elections.py** — ElectionType, Election, ElectionRound, ElectoralDistrict. **Dates live on both**: `Election.date` is the first round, `ElectionRound.date` the round's own polling day — a runoff sits weeks later and can cross into the next calendar year (2019 presidential: 22 Dec 2019, runoff 5 Jan 2020), so the election-level date mislabels round 2. Seed both with `set_election_dates` (official dates for all 25 elections / 34 rounds live in that command; add new years there). Result badges show a full date via `round_date_iso(er, election)` in app.py, which prefers the round date and falls back to the election's, then to the bare year — a missing date degrades silently, which is why every year except EU 2024 used to show only "2016".
- **participants.py** — Person (normalized_name for cross-election search), Party, ElectoralList, Candidacy, ElectedMandate, ParliamentMember. The last two are the two ways a *seat actually taken* is recorded: `ElectedMandate` hangs off a Candidacy (EU MEPs), `ParliamentMember` off an Election + Person (Sabor rosters — see pages-results.md).
- **results.py** — TurnoutData, ListResult, CandidateResult

## Election polling dates

Every date currently in the DB, as seeded by `set_election_dates` (that command is the source of truth — change it, not this table). Round 2 is the runoff; **bold** ones fall in the calendar year *after* the election's `year`, which is why `ElectionRound.date` exists.

| Type | Year | Round 1 | Round 2 |
|---|---|---|---|
| Predsjednički | 1992 | 2 Aug 1992 | — |
| Predsjednički | 1997 | 15 Jun 1997 | — |
| Predsjednički | 2000 | 24 Jan 2000 | 7 Feb 2000 |
| Predsjednički | 2005 | 2 Jan 2005 | 16 Jan 2005 |
| Predsjednički | 2009 | 27 Dec 2009 | **10 Jan 2010** |
| Predsjednički | 2014 | 28 Dec 2014 | **11 Jan 2015** |
| Predsjednički | 2019 | 22 Dec 2019 | **5 Jan 2020** |
| Predsjednički | 2024 | 29 Dec 2024 | **12 Jan 2025** |
| Društveno-političko vijeće | 1990 | 22 Apr 1990 | 6 May 1990 |
| Vijeće općina | 1990 | 22 Apr 1990 | 6 May 1990 |
| Županijski dom | 1993 | 7 Feb 1993 | — |
| Sabor | 1992 | 2 Aug 1992 | — |
| Županijski dom | 1997 | 13 Apr 1997 | — |
| Sabor | 1995 | 29 Oct 1995 | — |
| Sabor | 2000 | 3 Jan 2000 | — |
| Sabor | 2003 | 23 Nov 2003 | — |
| Sabor | 2007 | 25 Nov 2007 | — |
| Sabor | 2011 | 4 Dec 2011 | — |
| Sabor | 2015 | 8 Nov 2015 | — |
| Sabor | 2016 | 11 Sep 2016 | — |
| Sabor | 2020 | 5 Jul 2020 | — |
| Sabor | 2024 | 17 Apr 2024 | — |
| EU parlament | 2013 | 14 Apr 2013 | — |
| EU parlament | 2014 | 25 May 2014 | — |
| EU parlament | 2019 | 26 May 2019 | — |
| EU parlament | 2024 | 9 Jun 2024 | — |
| Lokalni (councils + assemblies + 2 kotari, lists + wards) | 1993 | 7 Feb 1993 | — |
| Lokalni (councils + assemblies, lists + wards) | 1997 | 13 Apr 1997 | — |
| Lokalni (councils + assemblies only) | 2001 | 20 May 2001 | — |
| Lokalni (councils + assemblies only) | 2005 | 15 May 2005 | — |
| Lokalni (all 9 types) | 2009 | 17 May 2009 | 31 May 2009 (round 3: 14 Jun 2009, Zlatar-Bistrica and Udbina only) |
| Lokalni (all 9 types) | 2013 | 19 May 2013 | 2 Jun 2013 |
| Lokalni (all 9 types) | 2017 | 21 May 2017 | 4 Jun 2017 |
| Lokalni (all 9 types) | 2021 | 16 May 2021 | 30 May 2021 (round 3: 13 Jun 2021, Kraljevec na Sutli only) |
| Lokalni (all 9 types) | 2025 | 18 May 2025 | 1 Jun 2025 |

Sabor and EU parlament are single-round by law. Lokalni share one polling day across all 9 sub-types, but only the executive offices (`local_mayor`, `local_city_mayor`, `local_county_prefect`) actually hold a runoff — councils and assemblies are decided in round 1, so only those three have a round-2 row in the DB. **Provenance**: EU 2024, presidential 1992/1997/2024 and lokalni 2025 were already stored before this table existed and agreed with it; the other 12 were added from public record and are worth spot-checking if a badge ever looks wrong.
