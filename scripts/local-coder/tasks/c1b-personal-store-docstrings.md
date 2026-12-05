---
id: c1b-personal-store-docstrings
kind: docs
allowed_paths:
  - src/aiplatform/personal/store.py
checks:
  - pydoclint src/aiplatform/personal/store.py
  - ruff check src/aiplatform/personal/store.py
  - ruff format --check src/aiplatform/personal/store.py
---
# Complete the Google-style docstrings in the personal store

## Goal
`pydoclint` (the repo's docstring checker) fails on `src/aiplatform/personal/store.py`:
`Records.columns`, `insert`, `update`, `delete` and `undo_last` lack `Args:` and `Returns:`
sections, and two `Raises:` sections name errors that the method body does not raise itself.

## How to work
- Run `pydoclint src/aiplatform/personal/store.py` first to see every complaint.
- Read `sed -n 1,60p src/aiplatform/personal/store.py`, then edit one method at a time with a
  short `python3 - <<'PY'` script that replaces the old docstring text with the new one, and
  re-run pydoclint after each.
- Look at `migrate` in the same file for the house style: `Args:` with one line per argument,
  `Returns:` with one line, `Raises:` with the error and when.
- Never wrap lines by hand: finish with `ruff format <file>`.

## Do
1. Add an `Args:` section naming every parameter except `self` (for example `table: A tracked
   table name.`, `actor: Who made the change, as the history row records it.`, `tier: The
   action tier, T1 by default.`), and a `Returns:` section where the method returns something.
2. Where pydoclint reports DOC502 (a `Raises:` section but no `raise` in the body), keep the
   sentence but move it out of the `Raises:` section into the summary paragraph, for example
   "Raises `RecordError` (from `columns`) for an unknown table." Do not add `raise` statements.
3. Keep every existing first line and sentence; only add sections or move the DOC502 text.

## Do not
Change any code: only docstrings may differ. No new imports, no renamed names, no changed
behaviour. Do not touch any other file.

## Done when
Every command under `checks` passes, and `git diff` shows only docstring lines changed.
