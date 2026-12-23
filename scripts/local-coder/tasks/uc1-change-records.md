---
id: uc1-change-records
kind: feature
risk: R2
priority: 9
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - src/aiplatform/aivault/changes.py
  - tests/aiplatform/test_uc1_change_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc1_change_records.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1_change_records.py
  - ruff format --check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc1_change_records.py
  - mypy --follow-imports=silent src/aiplatform/aivault/changes.py
  - pydoclint src/aiplatform/aivault/changes.py
---
# Change journal: read notes, write and read records

## Goal
In src/aiplatform/aivault/changes.py write the bodies of `read_note`, `save`, `load` and `recent`, exactly as their docstrings say. Delete only their `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Leave `commit`, `undo` and `_not_written` alone. Put the check of a loaded JSON object in small private helpers, one per part. Import with `from aiplatform.vault import layout, notes`.

`load` opens the file with `os.O_NOFOLLOW` and accepts only a regular file. An object with a missing or extra key can't be read. `recent` uses `load`.

## Tests
Create tests/aiplatform/test_uc1_change_records.py. Build a vault in tmp_path with `_system` and the folders of `layout.SUBDIRS` for all three classes.
- `read_note`: a note with `\r\n` and `é` comes back exactly; a missing note and a missing folder give None; `../x.md`, a symbolic link, a hard-linked note, one byte over the limit and bytes that are not UTF-8 raise the fixed sentence.
- `save` then `load` gives an equal `Change`, for a move with a None on each side, for each class and each state. The folder has mode 0o700 and the file 0o600.
- Saving the same id again replaces the state; no `.tmp` file is left.
- `os.fsync` or `os.replace` raising OSError (monkeypatch): the fixed sentence with no `__cause__`, no `.tmp` file, and an earlier record of that id is unchanged. `_system/changes` as a symbolic link to another folder: refused, and that folder stays empty.
- `load`: ids `../x`, `chg-1`, an unknown good id: "isn't recorded". Broken JSON, a list, version 2 and `true`, an unknown actor, kind, state or class, a missing key, an extra key, an edit with a number as `after`, and an `id` that differs from the file name: "can't be read". No message holds the word `secret-sentinel` when the record does.
- `recent`: newest first; another class is left out; `limit` 2 of 3; a broken record and `notes.txt` are skipped; no folder gives `[]`. With 5 records and `limit=2`, `load` is called twice (monkeypatch it to count).

## Read only these
- `sed -n 1,175p src/aiplatform/aivault/changes.py`
- `sed -n '/^def open_note/,$p' src/aiplatform/vault/layout.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
