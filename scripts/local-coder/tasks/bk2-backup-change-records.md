---
id: bk2-backup-change-records
kind: feature
risk: R2
priority: 9
steps: 40
minutes: 25
data_class: public
gates: [done:bk1g-backup-test-gaps]
allowed_paths:
  - scripts/phase0/starter-backup.sh
  - tests/aiplatform/test_bk1_vault_backup.py
  - tests/aiplatform/test_bk2_change_records.py
checks:
  - python -m pytest -q tests/aiplatform/test_bk2_change_records.py tests/aiplatform/test_bk1_vault_backup.py
  - ruff check tests/aiplatform/test_bk1_vault_backup.py tests/aiplatform/test_bk2_change_records.py
  - ruff format --check tests/aiplatform/test_bk1_vault_backup.py tests/aiplatform/test_bk2_change_records.py
  - bash -n scripts/phase0/starter-backup.sh
---
# Backup: keep the record of changes to notes

## Goal
The vault service keeps what it changed in the notes in `_system/changes/`, so the Owner can undo it. The backup leaves out all of `_system/`, so undo would not survive a disk loss. The rest of `_system/` can be rebuilt and stays out.
1. In scripts/phase0/starter-backup.sh, in `EXCLUDES`, replace `--exclude "${VAULT}/_system"` by the two pairs `--exclude "${VAULT}/_system/*" --exclude "!${VAULT}/_system/changes"`, in this order, at the end. restic reads a pattern that starts with `!` as an exception to the ones before it. Keep the array on one line.
2. The comment above `VAULT=` says: `_system/` is left out, except `changes/`, which nothing can rebuild.
3. In tests/aiplatform/test_bk1_vault_backup.py, change only the assertion about `/_system` in the test that the vault is backed up: it now expects both new pairs.
Nothing else in the script changes.

## Tests
Create tests/aiplatform/test_bk2_change_records.py. Import `SCRIPT`, `_run_script` and what else you need from tests.aiplatform.test_bk1_vault_backup.
- The backup call has `--exclude <vault>/_system/*` directly followed by `--exclude !<vault>/_system/changes`, and these are its last two pairs.
- No `--exclude` value is exactly `<vault>/_system`.
- In the script's text the `EXCLUDES=` line is there once and still names `*.db`, `*.db-wal`, `*.db-shm` and `*.db-journal`.
- The `!` reaches restic as it is: `bash -n` passes, and the call's argument starts with one `!` and no backslash.

## Read only these
- `sed -n '/^SQLITE_DIRS=/,/^EXCLUDES=/p' scripts/phase0/starter-backup.sh`
- `grep -n '_system' tests/aiplatform/test_bk1_vault_backup.py`
- `sed -n '/^def _parse_restic_calls/,/^class TestVaultBackup/p' tests/aiplatform/test_bk1_vault_backup.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py) or anything it pins. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. An independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
