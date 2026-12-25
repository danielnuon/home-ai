---
id: uc1-change-records
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [uc1a-read-and-save]
allowed_paths:
  - src/aiplatform/aivault/changes.py
  - tests/aiplatform/test_uc1_change_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc1_change_records.py tests/aiplatform/test_uc1a_read_and_save.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1_change_records.py
  - ruff format --check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1_change_records.py
  - mypy --follow-imports=silent src/aiplatform/aivault/changes.py
  - pydoclint src/aiplatform/aivault/changes.py
---
# Change journal: read records back

## Goal
In src/aiplatform/aivault/changes.py write the bodies of `load` and `recent`, exactly as their docstrings say. Delete only their `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. `read_note` and `save` are done: don't change them, nor `commit`, `undo` and `_not_written`.

How:
- `load`: open the file with `os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK`. A missing file or folder is "isn't recorded"; any other `OSError`, and anything but a regular file (`os.fstat`), is "can't be read". So are broken JSON (`ValueError` and `RecursionError`), a wrong shape, and an `id` in the record that isn't `change_id`.
- Two private helpers check the object and raise a plain `ValueError`: `_edit(value: object) -> Edit` and `_change(value: object) -> Change`. The keys must be exactly those `save` writes. `version` is the integer 1 and not `True`. `action` is empty or a full match of `ACTION_ID`; `undoes` is empty or a full match of `CHANGE_ID`. `edits` has 1 to `MAX_EDITS` entries.
- `recent`: names from `os.listdir`, keep full matches of `CHANGE_ID` plus `.json`, sort in reverse, call `load` one by one, skip a `ChangeError` and other classes, and stop at `limit`. A `limit` outside 1 to `RECENT_MAX` is moved to the nearest of the two.

## Tests
Create tests/aiplatform/test_uc1_change_records.py. Build the vault as tests/aiplatform/test_uc1a_read_and_save.py does.
- `save` then `load` gives an equal `Change` for each class and each state, with a None on each side of a move.
- `load` with the ids `../x`, `chg-1` and an unknown good id: "isn't recorded".
- `load`, parametrized over changes to a good record's JSON: a list, version 2, version `true`, an unknown actor, kind, state and class, a missing key, an extra key, an edit with a number as `after`, no edits, and another `id`: "can't be read". So are a file with `{` and a symbolic link to a good record.
- Each of those records holds the word `secret-sentinel` in a note's text; no message does, and `__cause__` is None.
- `recent`: newest first; another class is left out; `limit=2` of 3; a broken record and `notes.txt` are skipped; no folder gives `[]`. With 5 records and `limit=2`, `load` is called twice (monkeypatch it to count).

## Read only these
- `sed -n 18,75p src/aiplatform/aivault/changes.py`
- `sed -n '/^def _record/,/^def commit/p' src/aiplatform/aivault/changes.py`
- `sed -n 1,50p tests/aiplatform/test_uc1a_read_and_save.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names that are there stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path, id or text in an error message or a log unless a docstring says so. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
