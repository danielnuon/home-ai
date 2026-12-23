---
id: uc3-undo-change
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [uc2-commit-change]
allowed_paths:
  - src/aiplatform/aivault/changes.py
  - tests/aiplatform/test_uc3_undo_change.py
checks:
  - python -m pytest -q tests/aiplatform/test_uc3_undo_change.py tests/aiplatform/test_uc2_commit_change.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc3_undo_change.py
  - ruff format --check src/aiplatform/aivault/changes.py tests/aiplatform/test_uc3_undo_change.py
  - mypy --follow-imports=silent src/aiplatform/aivault/changes.py
  - pydoclint src/aiplatform/aivault/changes.py
---
# Change journal: undo and forget

## Goal
In src/aiplatform/aivault/changes.py write the bodies of `undo` and `forget`, exactly as their docstrings say, each holding the module's lock for all of it. Delete their `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments, and then `_not_written` and its import, which nothing uses any more.

## Tests
Create tests/aiplatform/test_uc3_undo_change.py. Build a vault in tmp_path with `_system` and the folders of `layout.SUBDIRS` for all three classes.
- Undoing a new note removes it, an edit restores the exact text, a removal brings the note back, a move puts it back. The returned change has kind `undo`, `undoes` set and state `done`; the first one is `undone`.
- Undoing the same change twice: "That change was already undone."
- Undo, then undo the undo: the note has the later text, the first change is `done`, and undoing it again works.
- A note edited by hand after the change: ChangeConflictError, the hand edit stays, the change stays `done`.
- A capture that was filed: undoing the capture is a conflict; after undoing the filing it works.
- A move whose old name is taken again: conflict, nothing changed.
- A `started` record of a move with only the new note made: undo removes it and the capture is untouched. With no edit made: the record becomes `undone` and no other record exists.
- An unknown id and `../x`: "That change isn't recorded."
- A restricted change is undone in its own class folder.
- Undoing an undo whose first change was forgotten works and raises nothing.
- `forget` removes the record and no note; `load` then says it isn't recorded. A broken record is removed too. An unknown id, `../x`, and a symbolic link named like a record: "That change isn't recorded.", and the link's target stays. `os.unlink` raising OSError: the fixed sentence with no `__cause__`.

## Read only these
- `cat src/aiplatform/aivault/changes.py`
- `sed -n 1,45p tests/aiplatform/test_uc2_commit_change.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
