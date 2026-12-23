---
id: bk1g-backup-test-gaps
kind: test
risk: R2
priority: 4
steps: 60
minutes: 40
data_class: public
gates: [done:bk1f-backup-test-reads-script]
allowed_paths:
  - tests/aiplatform/test_bk1g_backup_gaps.py
checks:
  - python -m pytest -q tests/aiplatform/test_bk1g_backup_gaps.py tests/aiplatform/test_bk1_vault_backup.py
  - ruff check tests/aiplatform/test_bk1g_backup_gaps.py
  - ruff format --check tests/aiplatform/test_bk1g_backup_gaps.py
---
# Vault backup: catch the changes the first tests miss

## Goal
In review, seven deliberate faults in scripts/phase0/starter-backup.sh passed every test. Create tests/aiplatform/test_bk1g_backup_gaps.py that fails on each. Change no script. Load the helpers with `from tests.aiplatform.test_bk1_vault_backup import SCRIPT, _get_path_args, _run_script`. Write a small helper that makes the five folders `etc_aiplatform`, `var_lib_aiplatform`, `var_aiplatform_gate`, `var_log_aiplatform_audit` and `var_backups_aiplatform_sqlite` under tmp_path.

## Tests
- With the folders and `Vault` there, `_get_path_args(restic_calls[0])` is exactly these six, in this order: etc, lib, gate, audit, Vault, sqlite.
- Without the audit folder: the other five, in order, and no log line has "WARN".
- `restic_calls[0]` has the pairs `--exclude` and each of `*.db`, `*.db-wal`, `*.db-shm`, `*.db-journal`.
- `restic_calls[1]` ends with exactly `--keep-within`, `7d`, `--keep-daily`, `30`, `--prune`.
- `Vault` is a plain file: the result is `[("same-disk", "failed")]`.
- In the script's text after `main() {`: `data_mounted && mode=two-drive` is there once, and each of these is there once: `same-disk "${INTERNAL_SET[@]}"`, `data_set=("${INTERNAL_SET[@]}"`, `internal "${INTERNAL_SET[@]}"`.
- `os.access(SCRIPT, os.X_OK)` is true.

## Read only these
- `sed -n '/^def _get_path_args/,/^class TestVaultBackup/p' tests/aiplatform/test_bk1_vault_backup.py`
- `sed -n '/^main() {/,$p' scripts/phase0/starter-backup.sh`

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
All checks pass.
