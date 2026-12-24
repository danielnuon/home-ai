---
id: ob6b-installer-mode
kind: fix
risk: R2
priority: 4
steps: 30
minutes: 20
data_class: public
depends_on: [ob6-outbox-folder]
allowed_paths:
  - scripts/install/install.sh
  - tests/aiplatform/test_ob6b_installer_mode.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob6b_installer_mode.py tests/aiplatform/test_ob6_outbox_folder.py
  - test -x scripts/install/install.sh
  - bash -n scripts/install/install.sh
  - ruff check tests/aiplatform/test_ob6b_installer_mode.py
  - ruff format --check tests/aiplatform/test_ob6b_installer_mode.py
---
# Installer: make it executable again

## Goal
The previous task changed the mode of scripts/install/install.sh from 755 to 644, so it can't be started by its name any more.
1. Run `chmod 755 scripts/install/install.sh`. Do this last, after any edit, because an edit can drop the mode again.
2. The comment above `ensure_dir /var/aiplatform/requests` is one very long line. Break it into comment lines of at most 100 characters, with the same words.

## Tests
Create tests/aiplatform/test_ob6b_installer_mode.py.
- scripts/install/install.sh is executable for owner, group and others (`stat().st_mode & 0o111 == 0o111`).
- The two lines before the `ensure_dir /var/aiplatform/requests` line are comments, and each is at most 100 characters.

## Read only these
- `sed -n '/aiplatform\/localqueue/,/config-applier/p' scripts/install/install.sh`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
