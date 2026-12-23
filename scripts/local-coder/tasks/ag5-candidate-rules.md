---
id: ag5-candidate-rules
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - src/aiplatform/aivault/candidates.py
  - tests/aiplatform/test_ag5_candidate_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag5_candidate_rules.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/candidates.py tests/aiplatform/test_ag5_candidate_rules.py
  - ruff format --check src/aiplatform/aivault/candidates.py tests/aiplatform/test_ag5_candidate_rules.py
  - mypy --follow-imports=silent src/aiplatform/aivault/candidates.py
  - pydoclint src/aiplatform/aivault/candidates.py
---
# Suggestions: which notes are worth a look

## Goal
Write the bodies this file marks with `_not_written("ag5-candidate-rules")`, exactly as their docstrings say. They are `watch_terms` and `find` in src/aiplatform/aivault/candidates.py. Leave `pick` alone. Read the notes once with one `SELECT rel, type, title, area, status, due, next_action, lead_days, mtime FROM notes ORDER BY rel` and decide the rule of each row in one private function that returns the rule and its detail or None; the watch rule comes after, for notes no other rule took. Import `suggested_edits` as a module for `WATCH_NOTE`; keep the functions short.

## Tests
Create tests/aiplatform/test_ag5_candidate_rules.py. Build an `Index` on `sqlite3.connect(":memory:", isolation_level=None)`, `migrate()` it and `upsert` notes from `parse_note`. `today` is 2026-12-23.
- One note per rule gives that rule and its exact detail.
- A waiting note with a past date is `waiting`, not `overdue`. Status `done` and `dropped` match nothing but `quick_note`.
- An obligation due in 10 days with `lead_days: 14` counts, with `lead_days: 9` it doesn't.
- `quiet`: 21 days counts, one second less doesn't. `due_soon`: today and in 3 days count, in 4 days not.
- A `captures/` note with a past `due` is only `quick_note`. `drafts/`, a path in `skip`, and `notes/Atlas-Watch.md` never appear.
- `watch`: a note that changed today and holds both words of `roof leak` matches; one with only `roof`, and one that changed 8 days ago, don't. A note another rule took isn't there twice.
- `watch_terms`: front matter, a heading and plain lines are ignored; `- roof leak: tell me` gives `roof leak`; `- ` and `- : x` give nothing; 25 lines give 20.
- An entry such as `" OR 1` raises nothing.

## Read only these
- `cat src/aiplatform/aivault/candidates.py`
- `sed -n 16,50p src/aiplatform/vault/index.py`
- `grep -n 'def upsert\|def search\|def migrate' src/aiplatform/vault/index.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
