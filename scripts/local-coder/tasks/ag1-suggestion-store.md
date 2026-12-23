---
id: ag1-suggestion-store
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 45
data_class: public
gates: [done:uc1-change-records]
allowed_paths:
  - src/aiplatform/aivault/suggestions.py
  - tests/aiplatform/test_ag1_suggestion_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag1_suggestion_store.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/suggestions.py tests/aiplatform/test_ag1_suggestion_store.py
  - ruff format --check src/aiplatform/aivault/suggestions.py tests/aiplatform/test_ag1_suggestion_store.py
  - mypy --follow-imports=silent src/aiplatform/aivault/suggestions.py
  - pydoclint src/aiplatform/aivault/suggestions.py
---
# Vault service: keep Atlas's suggestions

## Goal
Write the bodies this file marks with `_not_written("ag1-suggestion-store")`, exactly as their docstrings say. They are `save`, `load`, `every` and `remove` in src/aiplatform/aivault/suggestions.py. `_not_written` goes with the last body that uses it. Work like the journal's own store in src/aiplatform/aivault/changes.py (`save`, `load`), which is already written: folder made with mode 0o700 and refused when it is a link, a hidden temporary file, fsync, rename, folder fsync. Open the folder once with `O_DIRECTORY | O_NOFOLLOW` and use `dir_fd` for everything in it. A date in `at` or `moved` is checked with one regular expression.

## Tests
Create tests/aiplatform/test_ag1_suggestion_store.py. Use `tmp_path` with a `_system` folder.
- A suggestion with every field set comes back equal; so does one with no edits, and one whose edit has `before` None.
- The folder has mode 0o700, the file 0o600, and no `.tmp` file stays. Saving again replaces the record.
- `_system/suggestions` as a link to another folder: "The suggestion couldn't be saved." and nothing is written there.
- `os.replace` raising OSError with a path in its text: the fixed sentence, no cause shown (`__cause__` None, `__suppress_context__` True), no temporary file.
- `load`: an unknown id, `../x` and a number-like id without the pattern are "gone". Broken JSON, version 2, `True` as version, an unknown state, an unknown kind, `cls` restricted written as `RESTRICTED`, a record whose id is another one, a link, a file with two names (`os.link`) and one byte over the limit "can't be read".
- `every`: newest first, leaves out a broken record and `notes.txt`; no folder gives `[]`.
- `remove`: the record is gone; a second time is fine; a bad id is refused.

## Read only these
- `cat src/aiplatform/aivault/suggestions.py`
- `sed -n '/^def save/,/^def recent/p' src/aiplatform/aivault/changes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
