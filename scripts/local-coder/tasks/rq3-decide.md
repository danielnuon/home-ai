---
id: rq3-decide
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [rq2-read-export, ob4-brain-decisions]
allowed_paths:
  - src/control_center/backends/requests.py
  - tests/control_center/test_rq3_decide.py
checks:
  - python -m pytest -q tests/control_center/test_rq3_decide.py tests/aiplatform/test_pivot_contracts.py tests/control_center/test_rq2_read_export.py
  - ruff check src/control_center/backends/requests.py tests/control_center/test_rq3_decide.py
  - ruff format --check src/control_center/backends/requests.py tests/control_center/test_rq3_decide.py
  - mypy --follow-imports=silent src/control_center/backends/requests.py
  - pydoclint src/control_center/backends/requests.py
---
# Factory requests: approve and cancel

## Goal
In src/control_center/backends/requests.py write the bodies of `FileRequests.approve` and `FileRequests.cancel` exactly as the class docstring says, using the private reader. They are the last stubs: delete `_not_written` and the NoReturn import.

## Tests
Create tests/control_center/test_rq3_decide.py:
Use a real `Outbox` on a tmp_path folder and a written work.json.
- approve of a wait_owner request with its digest leaves exactly one file, <id>.approved.json, holding that digest.
- Nothing is written, and the documented ConflictError is raised, when: the state is each other one of `RequestState`; the digest is another valid one; the request's own digest is "" and the caller sends ""; the export's requirements and digest changed after `get`.
- An unknown id raises NotFoundError and a missing export ConflictError, for both methods; nothing is written.
- cancel leaves <id>.cancelled.json for planning, wait_owner, building, review and parked; merged and cancelled raise ConflictError("This request is already finished.").
- A second approve while the first file waits raises ConflictError from the outbox.

## Read only these
- `cat src/control_center/backends/requests.py`
- `cat src/control_center/backends/outbox.py`
- `sed -n 1,60p tests/control_center/test_rq2_read_export.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This carries the Owner's approval: an independent reviewer reads every line.

## Done when
All checks pass.
