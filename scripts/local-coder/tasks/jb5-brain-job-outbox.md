---
id: jb5-brain-job-outbox
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
gates: [done:ob3-brain-outbox, done:jb1-read-job]
allowed_paths:
  - src/control_center/backends/job_outbox.py
  - tests/control_center/test_jb5_brain_job_outbox.py
checks:
  - python -m pytest -q tests/control_center/test_jb5_brain_job_outbox.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/job_outbox.py tests/control_center/test_jb5_brain_job_outbox.py
  - ruff format --check src/control_center/backends/job_outbox.py tests/control_center/test_jb5_brain_job_outbox.py
  - mypy --follow-imports=silent src/control_center/backends/job_outbox.py
  - pydoclint src/control_center/backends/job_outbox.py
---
# Brain: hand a job to the queue

## Goal
In src/control_center/backends/job_outbox.py write the body of `JobOutbox.start`, exactly as its docstring says, and delete `_not_written`. Write the file with the private method of `Outbox` that ob3 made (`self._files._drop(item, "json", text)`); its ConflictError passes through. The queue's checks are in scripts/local-coder/job_requests.py: read them there, and keep the same input pattern and character rule in small private helpers here (Brain can't import that file).

## Tests
Create tests/control_center/test_jb5_brain_job_outbox.py. Use tmp_path as the folder and load scripts/local-coder/job_requests.py by path to check the result.
- For each kind, `job_requests.read_job` accepts the file that was written, and it holds what was asked.
- The id fully matches `job_requests.JOB_ID`; two calls give two ids and two files.
- A triage ignores the title and instructions sent and names every area given, one line each.
- Instructions `a\tb\r\nc\rd` + U+2028 + `e` arrive as `a b`, `c`, `d`, `e` on four lines; a title with the same breaks arrives on one line with spaces. A zero-width space and a NUL are removed. `read_job` accepts all of it.
- A title of only a zero-width space is blank.
- RefusedError, nothing written and the value not in the message: a blank title, blank instructions, a triage and a summary without notes, the paths `../x.md`, `notes/x.txt`, `_system/x.md`, `notes/a\nb.md`.
- The same note twice is written once.
- With 20 files waiting: ConflictError. Files that start with `.` don't count. A missing folder: ConflictError.

## Read only these
- `cat src/control_center/backends/job_outbox.py`
- `cat scripts/local-coder/job_requests.py`
- `cat src/control_center/backends/outbox.py`
- `sed -n '/^class JobNote/,$p' src/control_center/contract/vault.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
