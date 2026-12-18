---
id: rl1-rollup-new-day
kind: feature
priority: 32
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_aivault_rollup_day.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_rollup_day.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault tests/aiplatform/test_aivault_rollup_day.py
  - mypy src/aiplatform/aivault
---
# aivault: re-roll the rollups when the day changes

## Goal
`VaultService.refresh()` rewrites `_system/rollup-<class>.json` only for classes whose files
changed. The rollup's "due today" and "overdue" lists depend on `self.today()`, so after
midnight they are stale until someone edits a note. Fix that, with private names only:

- Add a private field `_rolled_on: date | None = field(default=None, init=False)` next to the
  other private fields.
- In `refresh()`, after computing `todo` from `changed(...)`: if `self._rolled_on` is not None
  and `self.today() != self._rolled_on`, also add every class already in `self._indexes` that
  is not in `todo` (rollup only: do NOT call `scan_class` for these extra classes, just
  `rollup(index, self.today())` under the class lock and write the file the same way).
  At the end set `self._rolled_on = self.today()`. Return all classes written.
- Do not change any docstring, signature or UPPER constant (they are pinned; Claude updates
  the docstring at review). NEVER edit `tests/aiplatform/test_pivot_contracts.py`.

Check `self.today()`'s return type first; if it returns a `datetime`, compare `.date()`.

## Read only these
- `sed -n 180,240p src/aiplatform/aivault/service.py`
- `grep -n "today" src/aiplatform/aivault/service.py`
- `grep -n "def \|VaultService(" tests/aiplatform/test_aivault_service.py | head -30` (how tests build a service on a temp vault; reuse that helper pattern, don't import private helpers)

## Tests (`tests/aiplatform/test_aivault_rollup_day.py`, about 5)
Build a service on a temp vault with a settable `today`.
1. First refresh writes the rollup; a second refresh on the same day with no change writes
   nothing (returns []).
2. Same files, `today` moved one day: refresh returns the indexed classes and the rollup file's
   content changes (a task due on the old day becomes overdue).
3. A day change does not rescan: patch `scan_class` in the module to count calls; it is not
   called for the re-rolled classes.
4. A class never indexed is not re-rolled.
