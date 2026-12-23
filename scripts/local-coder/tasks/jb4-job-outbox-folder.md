---
id: jb4-job-outbox-folder
kind: feature
risk: R2
priority: 8
steps: 40
minutes: 25
data_class: public
gates: [done:ob6-outbox-folder]
allowed_paths:
  - scripts/install/install.sh
  - tests/aiplatform/test_jb4_job_outbox_folder.py
checks:
  - python -m pytest -q tests/aiplatform/test_jb4_job_outbox_folder.py tests/aiplatform/test_ob6_outbox_folder.py
  - bash -n scripts/install/install.sh
  - ruff check tests/aiplatform/test_jb4_job_outbox_folder.py
  - ruff format --check tests/aiplatform/test_jb4_job_outbox_folder.py
---
# Installer: make Brain's job outbox folder

## Goal
In scripts/install/install.sh, directly after the line that makes /var/aiplatform/requests, add a comment line, "Jobs the Owner starts in Brain (draft, triage, summary) wait here for the local queue.", and `ensure_dir /var/aiplatform/job-requests "$OWNER" aiportal 770`. Change nothing else.

## Tests
Create tests/aiplatform/test_jb4_job_outbox_folder.py in the style of tests/aiplatform/test_ob6_outbox_folder.py.
- Exactly one uncommented line makes the folder, with owner "$OWNER", group aiportal and mode 770, inside the same shell function as the requests folder.
- `JOB_OUTBOX` in scripts/local-coder/job_requests.py and in control_center.backends.job_outbox name that same folder.

## Read only these
- `grep -n -B3 -A3 '/var/aiplatform/requests' scripts/install/install.sh`
- `cat tests/aiplatform/test_ob6_outbox_folder.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
