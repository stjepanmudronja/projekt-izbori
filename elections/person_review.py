"""Decisions from the person review page (`manage.py review_persons`).

The page lists what `merge_person_aliases --suggest` and `split_persons
--suggest` find, and the data owner marks each case. The decisions live in
person_review.json beside this file, keyed by names rather than row ids (ids
change when an election is re-imported), and the two commands read them every
run, as they read KNOWN_ALIASES and KNOWN_DISTINCT:

  merges: {"SHORT NAME|LONG NAME": {"decision": "same" | "different", "note", "date"}}
      "same" merges the shorter name into the longer, or the reverse for a
      woman who last stood under the shorter (`keeps_short`); "different" only stops
      the pair being suggested again.
  splits: {"NORMALIZED NAME|label": {"decision": "split" | "same", "groups":
           [{"label", "selectors": [[slug, year, district, list prefix], ...]}],
           "name" (as printed), "note", "date"}}
      "split" carves each group off onto a labelled namesake (KNOWN_DISTINCT
      rows); "same" marks the row as one person, so the weak signals (a long
      gap, two residences) stop raising it.
"""
import json
from pathlib import Path

PATH = Path(__file__).with_name('person_review.json')
# What Gemini answered about the strongest split cases: a hint on the review
# page, read by nothing that merges or splits.
GEMINI_PATH = Path(__file__).with_name('person_gemini.json')


def reviewed():
    try:
        data = json.loads(PATH.read_text(encoding='utf-8'))
    except FileNotFoundError:
        data = {}
    return {'merges': data.get('merges', {}), 'splits': data.get('splits', {})}


def gemini_merge_hints():
    """{merge pair key: {"verdict", "note", "sources"}}: Gemini's answers on
    merge pairs it could not settle (shown on the review page, no decision)."""
    try:
        return json.loads(GEMINI_PATH.read_text(encoding='utf-8')).get('merges', {})
    except FileNotFoundError:
        return {}


def gemini_hints():
    """{split case key: {"verdict", "note", "sources": [{"url", "check"}]}}. `check`
    is ok (the page opens and prints the surname), pdf (not opened), noname or
    closed (did not open)."""
    try:
        return json.loads(GEMINI_PATH.read_text(encoding='utf-8'))['cases']
    except FileNotFoundError:
        return {}


def save(data):
    PATH.write_text(json.dumps({'merges': data.get('merges', {}), 'splits': data.get('splits', {})},
                               ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
