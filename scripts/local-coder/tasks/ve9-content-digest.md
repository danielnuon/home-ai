---
id: ve9-content-digest
kind: fix
risk: R2
priority: 60
steps: 80
minutes: 50
data_class: public
depends_on: [ve6t-preserved-edit]
allowed_paths:
  - src/aiplatform/vault/index.py
  - src/aiplatform/vault/scan.py
  - tests/aiplatform/test_vault_index_upsert.py
  - tests/aiplatform/test_vault_interfaces.py
  - tests/aiplatform/test_index_digest_upgrade.py
checks:
  - python -m pytest -q tests/aiplatform/test_same_stamp_edit.py tests/aiplatform/test_index_digest_upgrade.py tests/aiplatform/test_vault_index_upsert.py tests/aiplatform/test_vault_interfaces.py tests/aiplatform/test_vault_scan.py tests/aiplatform/test_vault_watch_scan_cycle.py tests/aiplatform/test_aivault_service.py
  - mypy src/aiplatform/vault/index.py src/aiplatform/vault/scan.py
  - pydoclint src/aiplatform/vault/index.py src/aiplatform/vault/scan.py
  - ruff check src/aiplatform/vault tests/aiplatform/test_vault_index_upsert.py tests/aiplatform/test_vault_interfaces.py tests/aiplatform/test_index_digest_upgrade.py
  - ruff format --check src/aiplatform/vault tests/aiplatform/test_vault_index_upsert.py tests/aiplatform/test_vault_interfaces.py tests/aiplatform/test_index_digest_upgrade.py
---
# Notice a note whose text changed but whose timestamp didn't

## Finding from review
The scanner treats a note as unchanged when its timestamp matches the index. Sync tools and some
editors put the old timestamp back after a change, so the index can keep showing old text. The three
tests in test_same_stamp_edit.py show it and fail today. The scanner already reads every file, so
comparing a digest of its bytes costs almost nothing.

The reviewer approved this change to the index schema, including the two pinned values in
test_vault_interfaces.py.

## Read only these
- `sed -n 1,125p src/aiplatform/vault/index.py`
- `sed -n 1,82p src/aiplatform/vault/scan.py` and `grep -n -A8 "existing = {" src/aiplatform/vault/scan.py`
- `grep -n "SCHEMA\|migrate" -B3 -A14 tests/aiplatform/test_vault_interfaces.py`
- `sed -n 1,75p tests/aiplatform/test_vault_index_upsert.py`

## Do
1. index.py: add `digest TEXT NOT NULL DEFAULT ''` as the LAST column of `notes` in `SCHEMA`.
   `migrate` runs the schema, then reads `PRAGMA table_info(notes)` and, when `digest` is missing, runs
   `ALTER TABLE notes ADD COLUMN digest TEXT NOT NULL DEFAULT ''`. `upsert` takes a fourth argument
   `digest: str = ""` (add it to `Args`) and stores it.
2. scan.py: `_process` computes `hashlib.sha256(data).hexdigest()` from the bytes it read. A note is
   unchanged only when both its timestamp and its digest match the index. Pass the digest to `upsert`.
   `scan_class` loads `rel`, `mtime` and `digest`; adjust the type of `existing`. Update the sentence
   on `unchanged` in the docstring of `scan_class`.
3. test_vault_interfaces.py: update only the pinned values for `SCHEMA` and `Index.migrate`.
   test_vault_index_upsert.py: update only expected rows that now have the extra column.
4. Create test_index_digest_upgrade.py:
   - build an index file with the old `notes` table (the current `SCHEMA` text without the digest line)
     and one row, call `migrate()` twice: no error, the row is still there, its digest is `""`;
   - scan a class into that index with the note's timestamp unchanged: it counts as `indexed` once, and
     the next scan counts it as `unchanged`;
   - change only the front matter `due` from `2026-12-01` to `2026-12-02` and restore the timestamp with
     `os.utime(ns=...)`: the next scan stores the new date.

## Boundaries
Do not change `watch.py`, the search code or any other test. Synthetic notes in `tmp_path` only.

## Done when
Every check above passes in /work. Then submit.
