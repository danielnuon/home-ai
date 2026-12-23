---
id: bk1-vault-backup
kind: fix
risk: R2
priority: 2
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - scripts/phase0/starter-backup.sh
  - tests/aiplatform/test_bk1_vault_backup.py
checks:
  - python -m pytest -q tests/aiplatform/test_bk1_vault_backup.py
  - ruff check tests/aiplatform/test_bk1_vault_backup.py
  - ruff format --check tests/aiplatform/test_bk1_vault_backup.py
  - bash -n scripts/phase0/starter-backup.sh
---
# Backups: include the vault

## Goal
The vault at /Users/owner/Vault holds the Owner's notes, and no backup contains it. Spec v2 7.1 says the existing backups cover it.
In scripts/phase0/starter-backup.sh:
1. After the `SQLITE_COPIES=` line add `VAULT=/Users/owner/Vault` with a comment: the vault's own notes; `_system/` is left out because the vault service rebuilds it.
2. Add `"${VAULT}"` to `INTERNAL_SET`, before `"${SQLITE_COPIES}"`. Both the one-drive and the two-drive mode use that list, so nothing else needs it.
3. Add `--exclude "${VAULT}/_system"` to `EXCLUDES`.
4. In `backup()`, a missing path is skipped in silence. Keep that, but when the skipped path is `${VAULT}` call `log "WARN ${VAULT} is missing: not backed up"`.
5. At the end of `main`, `write_status "${mode}" ok` becomes: `ok` when `${VAULT}` is a folder, else `failed`, so a backup without the vault never reports success. It must not stop the script. Add a one-line comment there: a failed result makes `due` run the backup every hour until the vault is back, which is intended.
Change nothing else: no retention, repository, schedule or password line.

## Tests
Create tests/aiplatform/test_bk1_vault_backup.py. Don't run the whole script: it needs macOS. With Python, take from its text the lines that assign VAULT, SQLITE_COPIES, INTERNAL_SET and EXCLUDES, and the `log` and `backup` functions, put them in a temporary bash script with `ensure_repo() { :; }` and a stub RESTIC that appends its arguments, one per line, to a file, and run that with bash. Replace /Users/owner/Vault by a tmp_path folder in the copied text.
- With the vault present, the `backup` call gets the vault path, and `--exclude` followed by <vault>/_system.
- With it missing, the call has no vault path and the WARN line is printed.
- The text of `main` writes `failed` when the vault is missing: copy the lines that choose the result, with a stub `write_status`, and run them both ways.
- `*.db` is still excluded, and the `forget` call still has `--keep-within 7d --keep-daily 30`.
- In the script's text `main` still passes INTERNAL_SET in both modes.

## Read only these
- `sed -n 14,42p scripts/phase0/starter-backup.sh`
- `sed -n '/^backup()/,/^}/p;/^main()/,$p' scripts/phase0/starter-backup.sh`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line. The installed copy changes only when the Owner reruns the desk step.

## Done when
All checks pass.
