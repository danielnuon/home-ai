---
id: uc2-commit-change
kind: feature
risk: R2
priority: 9
steps: 90
minutes: 55
data_class: public
depends_on: [uc1-change-records]
allowed_paths:
  - src/aiplatform/aivault/changes.py
  - tests/aiplatform/test_uc2_commit_change.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc2_commit_change.py tests/aiplatform/test_uc1_change_records.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc2_commit_change.py
  - ruff format --check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc2_commit_change.py
  - mypy --follow-imports=silent src/aiplatform/aivault/changes.py
  - pydoclint src/aiplatform/aivault/changes.py
---
# Change journal: make a recorded change

## Goal
In src/aiplatform/aivault/changes.py write the body of `commit`, exactly as its docstring says. Delete only its `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. Leave `undo` and `_not_written` alone.

Use private helpers: one for the checks of step 1, one that makes one edit (compare, then create, replace or remove), one that puts made edits back. The lock is a private `threading.RLock` at module level, because `undo` holds it while it calls `commit`. `os.replace` takes `src_dir_fd` and `dst_dir_fd`. Every descriptor is closed.

## Tests
Create tests/aiplatform/test_uc2_commit_change.py. Build a vault in tmp_path with `_system` and the folders of `layout.SUBDIRS` for all three classes.
- A new note, a replaced one, a removed one and a move: the notes are right, the record is `done` and `load` equals the returned change. A replaced note keeps the bytes `\r\n`.
- `now` in another time zone: the id and `at` are in UTC.
- "That change isn't valid." and nothing on disk: no edits, 21 edits, the same path twice, `before` equal to `after`, both None, `../x.md`, `notes/x.txt`, a text over the limit, an unknown actor or kind, the action `a/b`, the undoes `x`.
- ChangeConflictError and no record: a new note whose name is taken, also by a note with the same text; a replaced note with other text; a removed note that is missing.
- When the record can't be saved (monkeypatch `save`), no note changes.
- Three edits (replace, create, remove). Making the second one fails, then in another case the third (monkeypatch the helper that makes one edit): OSError, every note is as before, no record and no hidden file is left.
- The same failure when a note already changed was edited by someone in between: that note keeps their text and the record stays `started`.
- A note that changes between step 2 and step 4 (monkeypatch `save` to edit it): conflict, and their text stays.
- `save` failing only for `done`: no error, the notes are changed and the record is `started`.
- The order: with the helper recorded, a change listed as remove, replace, create runs as create, replace, remove.
- A note folder that is a symbolic link: an error, and the linked folder stays empty.
- Ten threads each adding one line to the same note with their own before and after: exactly one wins, nine get a conflict.

## Read only these
- `cat src/aiplatform/aivault/changes.py`
- `sed -n '/^def _walk/,$p' src/aiplatform/vault/layout.py`
- `sed -n 1,40p tests/aiplatform/test_uc1_change_records.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
