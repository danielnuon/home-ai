---
id: vs1-scan-class
kind: feature
priority: 44
steps: 110
minutes: 45
data_class: public
depends_on: [vn3r-parse-note, vi2-index-remove]
allowed_paths:
  - src/aiplatform/vault/scan.py
  - tests/aiplatform/test_vault_scan.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_scan.py tests/aiplatform/test_vault_interfaces.py
  - ruff check src/aiplatform/vault/scan.py tests/aiplatform/test_vault_scan.py
  - ruff format --check src/aiplatform/vault/scan.py tests/aiplatform/test_vault_scan.py
---
# Vault scanner: write `scan_class`

## Goal
Spec v2 §7.3: keep each class's index in step with its folder. Write `scan_class` in
`src/aiplatform/vault/scan.py` exactly as its docstring says, and tests in a new file
`tests/aiplatform/test_vault_scan.py`. Then delete `_not_written` and the `NoReturn` import
from that file.

## How to work
- Read all of `src/aiplatform/vault/scan.py` (it is short). Read only these signatures:
  `grep -n "^def \|^class " src/aiplatform/vault/layout.py src/aiplatform/vault/notes.py
  src/aiplatform/vault/index.py` and the docstring of `open_note`
  (`grep -n "def open_note" -A 30 src/aiplatform/vault/layout.py`).
- Read every note ONLY through `open_note(root, cls, rel)` and `os.read` on the descriptor
  it returns (loop until empty). Never call `open()`, `Path.read_text` or `os.open`: a pin
  test fails if you do.
- To find what is already indexed, query `index.conn`: `SELECT rel, mtime FROM notes`.
- Replace ONLY the `_ = (...)` and `_not_written("...")` lines of the function(s) you write.
  Do not change docstrings, signatures, constants or other functions:
  `tests/aiplatform/test_vault_interfaces.py` pins them and fails if you do.
- Standard library only. Small private helpers are fine (keep ruff's complexity under 10).
- Every test has a one-line docstring and `-> None`, and checks exact values.
- Run `ruff format` on your files before finishing.

## Tests (about 10), using a `tmp_path` vault with `layout.SUBDIRS` folders created
1. Two valid notes are indexed (`indexed == 2`) and searchable with `index.search`.
2. A second scan with nothing changed gives `unchanged == 2`, `indexed == 0`.
3. Changing a note (and its mtime via the `stat` stub or `os.utime`) re-indexes it.
4. Deleting a note file removes it from the index (`removed == 1`).
5. A note with bad front matter (`type: bogus`) is recorded in `problems` (count and row).
6. A symlinked note and a hard-linked note are `skipped`, never indexed.
7. Hidden files and folders (`.obsidian/x.md`, `notes/.secret.md`) are never read.
8. A non-UTF-8 note is a problem with message "not UTF-8".
9. `notes/readme.txt` is skipped.
10. Notes of another class folder are never indexed (scan INTERNAL with notes in
    `restricted/notes/`).
