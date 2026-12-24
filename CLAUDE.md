# CLAUDE.md

Guidance for Claude Code in this repository. **This file is an index**: it holds the rules that apply to any change. The details (sources, verified figures, per-page behaviour) are in `docs/`. **Read the matching doc before changing an area.**

## Project

"Projekt Izbori" — a Croatian elections data platform. Results of presidential, Sabor, EU parliament and local elections, 1990-2025, in one PostgreSQL database, with cross-election politician search and analytics.

- **Django 6.0** owns the schema, the admin and the import commands (`elections/`).
- **Flask** (`app.py` + `webapp/`, port 5001) serves the site: `templates/index.html` + `static/js/`, plain scripts, Bootstrap, Chart.js, SheetJS, html2canvas and jsPDF from CDN.
- PostgreSQL 16, database `projekt_izbori`, local socket, no password or `.env`. Python 3.12 in `./venv`.
- Source files are in `files/` (not in git).

## Docs

| Working on | Read |
|---|---|
| Any import, curation, fetch or OCR command | [docs/commands.md](docs/commands.md) |
| Tests, dependencies, database access | [docs/development.md](docs/development.md) |
| Models, county codes, polling dates | [docs/schema.md](docs/schema.md) |
| Importer base, polling stations as places, presidential, EU | [docs/import-base.md](docs/import-base.md) |
| Sabor 2000-2024 imports, seats, rosters | [docs/import-sabor.md](docs/import-sabor.md), [docs/sabor_polling_station_fix.md](docs/sabor_polling_station_fix.md) |
| Sabor 1990, 1992, 1995; Županijski dom 1993, 1997 | [docs/import-sabor-1990s.md](docs/import-sabor-1990s.md) |
| Local elections 1993-2025, council candidates, list leaders | [docs/import-lokalni.md](docs/import-lokalni.md) |
| What is in `files/` | [docs/data-files.md](docs/data-files.md) |
| Party names, merging and splitting people, titles | [docs/people-and-parties.md](docs/people-and-parties.md) |
| Caches, slow queries, warm-up | [docs/performance.md](docs/performance.md) |
| `webapp/` modules, script order, colours, phone width, PDF export, page titles | [docs/frontend.md](docs/frontend.md) |
| Početna, Sabor (simulator, prediction, rules), Predsjednički, Lokalni, Prema lokaciji, Općine i gradovi | [docs/pages-results.md](docs/pages-results.md), [docs/lokalni_county_level_kinds.md](docs/lokalni_county_level_kinds.md) |
| Political offices and badges, Stranke, Snaga stranaka, Prelasci, Najvjerniji, Koalicije | [docs/pages-people-parties.md](docs/pages-people-parties.md) |
| Karta općina, Izlaznost changes, Žene, Ponovni izbor, Manjinski zastupnici, Bez protukandidata, Pokrivenost, Sabor danas, Politička situacija, Stranački kompas | [docs/pages-analytics.md](docs/pages-analytics.md) |

Open ideas and next steps are in `TODO.md` (Croatian, checkboxes): tick or remove an item when it is done, and add new requests from the data owner there.

## Commands

```bash
source venv/bin/activate
python app.py                                    # the site, port 5001
python manage.py runserver                       # Django admin
python manage.py makemigrations elections && python manage.py migrate

python -m unittest discover -s tests -t . -v     # all checks: data (~25 s) and browser (~70 s)
python -m unittest tests.test_data -v            # data checks only
python -m unittest tests.test_browser -v         # browser checks only (needs requirements-dev.txt)

python manage.py import_sabor --year 2024        # also import_presidential, import_eu_parliament, import_local, ...
# After an import, re-run the curation commands (all idempotent, most take --dry-run):
python manage.py merge_person_aliases
python manage.py split_persons
python manage.py rekey_stations                  # ~10 min

# Ad-hoc queries outside manage.py:
DJANGO_SETTINGS_MODULE=projekt_izbori.settings python -c "import django; django.setup(); ..."
```

## Rules for every change

**Tests**
- The checks are read-only and run against the live database. Never use `manage.py test`: it would build an empty one.
- Run the data checks after any import, merge/split command, or change to the data or an endpoint; run the browser checks after any front-end change.
- When a verified figure legitimately changes, update the expected value in the same commit and say why.

**Schema**
- Two ORMs read one database. A schema change needs the Django field and migration **and** the same column in `webapp/models.py`.
- County codes: `01`-`21` real (`21` = Grad Zagreb), `00` = abroad, `99` = national summary. National totals must not count `99` as a county.

**Data**
- Views read the database, never the `*_data.py` transcriptions.
- The Županijski dom and the 1990 chambers are election types of their own; never add their seats or electorate to the Sabor's.
- Not every year has every level: 1992/1997 presidential and 1992/1995 Sabor are national or per-contest summaries, and Sabor 2000 has districts I-X only (140 of 151 seats). Say so on the page rather than showing zeros.
- Sabor turnout fields are the general ballot; district XII voters are in `TurnoutData.minority_*`.
- Polling stations are places, not numbers: DIP renumbers them between elections.
- Do not "correct" a source's own inconsistencies. They are stored as printed, and the exceptions are listed with their evidence in the importers.

**People and parties**
- `Person` is matched by `normalized_name`; namesakes are told apart by `Person.disambiguation`. Merges (`KNOWN_ALIASES`) and splits (`KNOWN_DISTINCT`) are curated with evidence, never automatic, except hyphen spellings.
- Link people by `person_id`, not by name.
- `ListHolder` and `ListCandidate` protect their Person: any command that merges or deletes people must carry those rows too.
- **A party that changes its name is another party** (the data owner's rule). The exceptions are `PARTY_JOINED_OLD_NAMES` in `webapp/common.py`: HNS, MOST and DP.

**Backend**
- Imports go one way: `core`/`models` ← `common` ← area modules. A helper two areas need belongs in `common`.
- Declare every module-level cache as `data_cache({})` so it clears when the data changes; use `@static_cache` only where the result depends on nothing but the URL and the database.
- For sums over `ListResult` / `CandidateResult`, fetch the list or candidacy ids first and use `any_of(column, ids)` for long id lists; one grouped query for all rounds, not one per round. Measure before optimising.

**Front end**
- All scripts share one global scope and load in the template's order; `boot.js` stays last. Code that runs at load time may not call a function from a later file, and no name may be declared twice.
- The site's text is Croatian. Every page opens with a short grey description: update it when the page gains or loses a feature.
- Party colours come only from `static/js/party-colors.js` (`partyColor`, and `colorsForParties` for a legend): the party's logo colour, else Wikidata's; names go in biggest first, so the smaller of two alike changes.
- Never cut party or list names with "…"; let them wrap. Exceptions: PDF exports, and result-bar labels, cut at 60 characters with the full name on hover.
- Nothing may make a page wider than the screen: wide tables go in `.table-responsive`.
- A new page needs its module and URL, a `PAGE_META` entry in `webapp/meta.py`, and, if slow, a place in `WARM_URLS`. New cross-election analyses go under Analitika.

## Workflow

- **Commit frequently**, after each meaningful unit of work, with a concise message saying what changed and why ("Add election data parser", "Fix vote counting logic").
- **Always push** to GitHub so work is never lost.
- **Keep the docs current**: write details of a new feature, source or decision into the matching file in `docs/`, in the same commit. Change this file only for a rule that applies across areas or a new doc, and keep it short: it is loaded in full every session.
