# Commands

Every import, OCR, curation and fetch command, with its notes.

```bash
source venv/bin/activate

# Run imports
python manage.py import_presidential
python manage.py import_eu_parliament                 # defaults to --year 2024
python manage.py import_eu_parliament --year 2019     # 2019+ live in {year}/CSV/
python manage.py import_eu_parliament --year 2014     # 2014 file has a different layout (see eu_parliament.py YEAR_CONFIG)
python manage.py import_eu_parliament --year 2013     # Croatia's first EP election (April 2013, 12 seats for partial term)
python manage.py import_sabor                         # defaults to --year 2024
python manage.py import_sabor --year 2020             # other years live in {year}/CSV/
python manage.py import_sabor --year 2015             # 2015 uses the 2020/2024 filename convention
python manage.py import_sabor --year 2011             # routed to SaborLegacyImporter (sabor_legacy.py)
python manage.py import_sabor --year 2003            # Sabor2003Importer (sabor_2003.py); 152-seat Sabor (4 diaspora seats)
python manage.py import_sabor --year 2000            # Sabor2000Importer (sabor_2000.py); districts I-X only, 140 of 151 seats
python manage.py import_sabor --year 1995            # Sabor1995Importer (sabor_1995.py); transcribed report, 127 seats, four separate contests
python manage.py import_sabor_1990 [--chamber dpv|vo|vur|all] # 1990 Društveno-političko vijeće (80 units) + Vijeće općina (115) + Vijeće udruženog rada (156); sabor_1990.py, each its own election type, two rounds
python manage.py import_sabor --year 1992            # Sabor1992Importer (sabor_1992.py); transcribed report, 138 seats, list + 60 districts + 4 minority units
python manage.py import_zupanijski_dom               # defaults to --year 1997 (upper house) — separate chamber, own election type
python manage.py import_zupanijski_dom --year 1993   # the chamber's first election; same importer, own data module
swiftc -O tools/pdf_text.swift -o tools/pdf_text && tools/pdf_text <pdf> > out.txt  # text-layer PDFs (2005 + 2009 lokalni) via PDFKit
python tools/pdf_glyph_text.py <pdf> > out.txt  # PDFs whose fonts have no Unicode mapping (2001 lokalni); plain Python
swiftc -O tools/pdf_ocr.swift -o tools/pdf_ocr && tools/pdf_ocr <pdf> > out.tsv   # OCR a scanned PDF (PDFKit + Vision): one box per text run with its position
swiftc -O tools/pdf_ocr_crops.swift -o tools/pdf_ocr_crops                         # OCR listed page regions on their own (CROP_LINES=1: one line per text line)
# 1993 lokalni, from scratch: OCR straightened (deskew), then one crop pass (re-run --missing-crops after parser changes), then import
OCR_DESKEW=1 tools/pdf_ocr <pdf> > files/Rezultati_lokalni_izbori/1993/ocr/<name>.tsv
python -m elections.importers.local_1993_parse --crops <ocr dir> <pdf dir> | CROP_LINES=1 tools/pdf_ocr_crops > <ocr dir>/crops.tsv
python -m elections.importers.local_1993_parse --missing-crops <ocr dir> <pdf dir> | CROP_LINES=1 tools/pdf_ocr_crops >> <ocr dir>/crops.tsv
# 1990 Vijeće udruženog rada: OCR (vur.tsv), crop re-reads, check, write sabor_1990_vur_data.py (refuses while any check fails)
python -m elections.importers.sabor_1990_vur_parse --missing-crops files/rezultati_sabor/1990/ocr files/rezultati_sabor/1990 | CROP_LINES=1 tools/pdf_ocr_crops >> files/rezultati_sabor/1990/ocr/vur_crops.tsv
python -m elections.importers.sabor_1990_vur_parse files/rezultati_sabor/1990/ocr [--write]
python -m elections.importers.local_1993_parse <ocr dir>       # every check, without touching the DB
# 1997 lokalni, from scratch: OCR every PDF into 1997/ocr/, then the two re-read passes, then import
python -m elections.importers.local_1997_parse --columns <ocr dir> <pdf dir> | CROP_LINES=1 tools/pdf_ocr_crops > <ocr dir>/columns.tsv
python -m elections.importers.local_1997_parse --names <ocr dir> <pdf dir> | CROP_LINES=1 tools/pdf_ocr_crops > <ocr dir>/names.tsv
python -m elections.importers.local_1997_parse <ocr dir>       # every check, without touching the DB
python tools/extract_scanned_pdf.py <pdf> <out-dir>  # render a scanned PDF's pages to PNG (no poppler/OCR needed; handles the 1992, 1993, 1995 and 1997 reports)
python manage.py import_sabor --year 2007             # same legacy importer; 153-seat Sabor (5 diaspora seats)
python manage.py import_sabor --district 12 --wipe-district  # re-import single district (applies to --year)
python manage.py import_local [--year 2025|2021|2017|2013|2009|2005|2001|1997|1993] [--wipe]  # 2009/2005/2001 read PDF text dumps, 1997 and 1993 OCR of scans (local_2009.py, local_2005.py, local_2001.py, local_1997.py, local_1993.py)  # --wipe deletes that year's local elections first (~10 min per year)
python manage.py sync_sabor [--dry-run]                # the current Sabor from sabor.hr (MPs, party, club, mandate status); ~7 min; the running site does it weekly
python manage.py set_election_dates [--dry-run]         # polling dates on elections + rounds
python manage.py set_sabor_members --year 2011 [--dry-run]  # roster of a Sabor saziv (pre-2015 years; 2003 + 2007 + 2011 defined)
python manage.py normalize_persons [--dry-run]
python manage.py merge_person_aliases [--dry-run]      # curated same-person name variants + automatic hyphen-spelling merges
python manage.py merge_person_aliases --suggest        # list new middle-name splits for review; pairs in the same načelnik/gradonačelnik/župan race (never both in one election) come first, "likely the SAME person", then pairs on one town's council or one county's assembly lists; labelled (split) rows are never offered
python manage.py fix_sabor_minority_turnout [--year Y] [--apply]  # fill TurnoutData.minority_* (district XII voters) for Sabor 2015-2024 from the local files, turnout only; checks the general figures match DIP's stored ones; idempotent
python manage.py split_persons [--dry-run]             # curated namesake splits (KNOWN_DISTINCT); re-run after imports, like merge_person_aliases
python manage.py split_persons --suggest               # Persons that look like 2+ people: same-round clashes, 1990 residences, different counties, different towns, 15+ year gaps, different Sabor districts, council and assembly lists included; executive races print their nominating parties
python manage.py review_persons [--port 5055]          # local review page (127.0.0.1 only, not the site) for both suggest lists: the data owner marks each case; every click saves to elections/person_review.json (elections/person_review.py), keyed by names; decided cases leave both --suggest lists
python manage.py review_persons --apply                # run merge_person_aliases + split_persons, which read person_review.json on every run ("same" merges = KNOWN_ALIASES rows, "split" groups = KNOWN_DISTINCT rows with selectors [slug, year, district, list-name prefix], "same" on a split case = KNOWN_SAME, "different" only silences the pair); restart Flask after
python manage.py rekey_stations [--only 'lokalni 2017'] [--dry-run]  # attach results to the place they were reported at, not the station number (re-run after imports)
python manage.py normalize_municipalities [--dry-run]  # merge "GRAD X"/"OPĆINA X" dup munis
# Who nominated each načelnik / gradonačelnik / župan candidate (2009-2025): fetch DIP's archive files, then link them
python tools/fetch_local_nominators.py [--year 2025]     # ~580 small files a year into Rezultati_lokalni_izbori/<year>/predlagatelji/, skips existing
python manage.py set_local_nominators [--year 2025] [--dry-run]   # fills ElectoralList.parties; 2009 from the report text; re-run after import_local --wipe
# Every council and county assembly candidate, 2021 and 2025 (2013/2017 publish only leaders): fetch DIP's candidate PDFs, then import
python tools/fetch_local_candidates.py [--year 2025]     # ~576 PDFs a year (KandidRjeSlu_<kind>_<county>_<town>.pdf) + towns.json into Rezultati_lokalni_izbori/<year>/kandidati/, skips existing; slow (DIP throttles)
python manage.py import_local_candidates [--year 2025] [--dry-run]   # ListCandidate rows; replaces the year's; then run merge_person_aliases and split_persons
python manage.py clean_person_titles [--dry-run]       # strip academic titles from Person rows, merge with un-titled twin if one exists. `clean_candidate_name` (name_utils.py) handles dotted prefixes run-together or space-separated (mr.sc., prof. dr. sc.), trailing suffixes (, dipl.iur.), and spelled-out titles with no dot (akademik, akademkinja); in a name printed in capitals, also titles and occupations with no comma at either end ("BOŽIDAR ČOHAR DR.MED.", "IVAN TRGOVEC magistar prava", "ROBERT RADOJKOVIĆ Talijan" — any lowercase word outside the capitals), undotted leading DR/MR/MED/ING/INŽ/OECC (OCR, the 1990 report, list leaders) and a late father's name ("pok. Ivan", "POK DARKA"); a string with a dash, bracket, comma or digit is a list label and only loses dotted/comma titles. A "sin X" / "kći X" suffix is kept for `split_birth_year`, which makes it the label (the two 2017 Ivica Klanacs of one race). The command renames 1993/1997 ward lists to match (the importer names them "<cleaned name> (<party>)", so a stale name would make a re-import add a second list) and merges through `merge_person_aliases._absorb`, so a titled row's Sabor roster seat moves instead of cascading away (AK. VLATKO PAVLETIĆ 1995, OECC. NADAN VIDOŠEVIĆ 1993). First run: 25 merged, 31 stripped; every result count unchanged. Real surnames that look like titles stay (Josip/Martin Dent, Stefano Doc). Mayor list names keep the printed occupation, since local.py keys lists on the raw cell

# Django
python manage.py runserver
python manage.py makemigrations elections
python manage.py migrate

# Flask analytics app
python app.py  # runs on port 5001

# Regression checks against the live database (read-only, ~25 s)
python -m unittest discover -s tests -t . -v
```
