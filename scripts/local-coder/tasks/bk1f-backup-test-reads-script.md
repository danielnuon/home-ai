---
id: bk1f-backup-test-reads-script
kind: fix
risk: R2
priority: 2
steps: 60
minutes: 45
data_class: public
depends_on: [bk1-vault-backup]
allowed_paths:
  - scripts/phase0/starter-backup.sh
  - tests/aiplatform/test_bk1_vault_backup.py
checks:
  - python -m pytest -q tests/aiplatform/test_bk1_vault_backup.py
  - ruff check tests/aiplatform/test_bk1_vault_backup.py
  - ruff format --check tests/aiplatform/test_bk1_vault_backup.py
  - bash -n scripts/phase0/starter-backup.sh
  - test -x scripts/phase0/starter-backup.sh
  - grep -q "read_text" tests/aiplatform/test_bk1_vault_backup.py
  - '! grep -n "local repo=" tests/aiplatform/test_bk1_vault_backup.py'
---
# Vault backup: test the real script

## Goal
Review fixes for bk1. The script's logic is right; its test is not. The test holds a typed-in copy of the script, so it passes even when scripts/phase0/starter-backup.sh is broken. One test also needs /etc/aiplatform, which exists on neither CI nor most machines.

1. scripts/phase0/starter-backup.sh lost its executable bit: `chmod 755` it. Put the comment at the end of the `write_status` line on a line of its own above it. Split the one-line `for` loop in `backup()` over several lines. Change no behavior.
2. Rewrite `_build_script` in tests/aiplatform/test_bk1_vault_backup.py so every tested line comes from the script's text: `SCRIPT = Path(__file__).resolve().parents[2] / "scripts/phase0/starter-backup.sh"` and `SCRIPT.read_text()`.
   - Take the lines that start with `SQLITE_COPIES=`, `VAULT=`, `INTERNAL_SET=` and `EXCLUDES=`; the `log()` line; the `backup()` function from its first line to the next line that is only `}`; and, from `main`, the text from `if [[ -d "${VAULT}" ]]` to its `fi`. A small helper that asserts exactly one match for each keeps a later edit from passing in silence.
   - Then replace, in the taken text only, `/Users/owner/Vault` with the test's vault, and the other absolute folders `/etc/aiplatform`, `/var/lib/aiplatform`, `/var/aiplatform/gate`, `/var/log/aiplatform/audit` and `/var/backups/aiplatform/sqlite` with folders of the same path under `tmp_path`, which the test creates.
   - Only `ensure_repo`, `write_status`, `RESTIC` and `mode=same-disk` are stubs. `log` prints to stdout, so read the WARN line there.

## Tests
Keep the behaviors that are tested now, and make them exact:
- Vault present: the paths of the `backup` call are exactly the six folders, in the order of INTERNAL_SET, and `--exclude` is followed by `<vault>/_system`.
- Vault missing: the paths are the other five, and exactly one line ends with `WARN <vault> is missing: not backed up`. Another missing folder is left out with no WARN line.
- The result is `ok` with the vault and `failed` without it, or when the vault is a plain file; the script exits 0 each time.
- The four `*.db` excludes are there, and the `forget` call ends with `--keep-within 7d --keep-daily 30 --prune`.
- In the text of `main`, `"${INTERNAL_SET[@]}"` is used three times: the same-disk backup, `data_set`, and the backup to the working drive.
- The script is executable (`os.access(SCRIPT, os.X_OK)`).

Before you submit, prove the test reads the script: change `/_system` in the script to `/_sys`, run the test and see it fail, then change it back.

## Read only these
- `sed -n 26,42p scripts/phase0/starter-backup.sh`
- `sed -n '/^backup()/,/^}/p;/^main()/,$p' scripts/phase0/starter-backup.sh`
- `sed -n '/^def _parse_restic_calls/,/^class /p' tests/aiplatform/test_bk1_vault_backup.py`

## Boundaries
Only the listed paths. Change no retention, repository, schedule or password line. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
