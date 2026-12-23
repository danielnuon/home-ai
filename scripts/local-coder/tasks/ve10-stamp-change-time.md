---
id: ve10-stamp-change-time
kind: fix
risk: R1
priority: 61
steps: 40
minutes: 25
data_class: public
depends_on: [ve9-content-digest]
allowed_paths:
  - src/aiplatform/vault/watch.py
  - tests/aiplatform/test_vault_watch_change_time.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_watch_change_time.py tests/aiplatform/test_vault_watch.py tests/aiplatform/test_vault_watch_scan_cycle.py
  - mypy src/aiplatform/vault/watch.py
  - pydoclint src/aiplatform/vault/watch.py
  - ruff check src/aiplatform/vault/watch.py tests/aiplatform/test_vault_watch_change_time.py
  - ruff format --check src/aiplatform/vault/watch.py tests/aiplatform/test_vault_watch_change_time.py
---
# Start a scan when a note changes but keeps its size and timestamp

## Finding from review
`stamp` decides whether a class is scanned at all. It sees note count, newest modified time and total
size, so a same-size edit that restores the old modified time never starts a scan. The file system's
change time (`st_ctime_ns`) moves on every edit and programs can't set it back.

## Read only these
- `sed -n 14,65p src/aiplatform/vault/watch.py`
- `sed -n 1,75p tests/aiplatform/test_vault_watch.py`

## Do
1. watch.py, `stamp`: the newest time is the largest of `st_mtime_ns` and `st_ctime_ns` over the notes
   and over each walked folder. Call `os.lstat` once per path. Update the `Stamp` text and the
   docstring to say "modified or change time". Nothing else changes.
2. New tests in test_vault_watch_change_time.py, on real files in `tmp_path`:
   - replace a note's text with other text of the same length, restore its modified time and its
     folder's with `os.utime(ns=...)`: `changed` returns that class, and a second call returns none;
   - patch `os.lstat` so a note has `st_ctime_ns` larger than its `st_mtime_ns`: the stamp's time is the
     change time; with the values swapped it is the modified time.
   Make the first test sure on coarse clocks: before the edit, wait until a new temporary file's
   `st_ctime_ns` differs from the note's, for at most 2 seconds.

## Boundaries
No change to `changed`, the scanner or other tests.

## Done when
Every check above passes in /work. Then submit.
