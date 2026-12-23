---
id: ob6-outbox-folder
kind: feature
risk: R2
priority: 4
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - scripts/install/install.sh
  - tests/aiplatform/test_ob6_outbox_folder.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob6_outbox_folder.py
  - ruff check tests/aiplatform/test_ob6_outbox_folder.py
  - ruff format --check tests/aiplatform/test_ob6_outbox_folder.py
  - bash -n scripts/install/install.sh
---
# Installer: make Brain's outbox folder

## Goal
Brain leaves the Owner's decisions for the queue in /var/aiplatform/requests. The folder must exist before the first one. In scripts/install/install.sh, directly after the line `ensure_dir /var/aiplatform/localqueue "$OWNER" aiportal 750`, add a two-line comment and `ensure_dir /var/aiplatform/requests "$OWNER" aiportal 770`. The comment says: Brain (aiportal) adds the Owner's confirmed requests and approvals, the local queue (the Owner) checks and removes them, and nobody else can open the folder. Change nothing else.

## Tests
Create tests/aiplatform/test_ob6_outbox_folder.py. Read the script as text.
- Exactly one uncommented line makes /var/aiplatform/requests, with owner "$OWNER", group aiportal and mode 770.
- It comes after the localqueue line and inside the same shell function (no line that is only a closing brace between them).
- `OUTBOX` in scripts/local-coder/outbox.py and in control_center.backends.outbox name that same folder.

## Read only these
- `sed -n '/var\/aiplatform\/updates/,/config-applier/p' scripts/install/install.sh`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
