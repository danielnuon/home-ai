---
id: sf1-review-fields
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [vg3-verify-wiring]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_sf1_review_fields.py
checks:
  - python -m pytest -q tests/aiplatform/test_sf1_review_fields.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_review_fields.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_review_fields.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: record each branch's commit and risk for the integrator

## Goal
The integrator (scripts/local-coder/integrator.py, `ready`) reads `sha` and `risk` for each task in the queue's `status.json`, and only acts on tasks whose `review` is `"approve"`. The queue never writes `sha` or `risk`, so the integrator finds no work. Add them in scripts/local-coder/task_queue.py:

1. `publish`: after the commit step, read the commit id with `git -C <clone> rev-parse HEAD` (`subprocess.run(..., capture_output=True, text=True, check=False, timeout=60)`); a non-zero exit returns `(False, "failed: rev-parse")`. Return it alongside the branch: change the return to `(True, branch, sha)` and the failure returns to `(False, note, "")`, and update the one caller in `attempt`.
2. `attempt`: the success outcome becomes `{"ok": True, "branch": where, "sha": sha, "risk": risk, "note": note}` where `risk` is the spec front matter's `risk` if it is `"R0"`, `"R1"` or `"R2"`, else `"R1"` (read the front matter with `parse_front` from the spec text `attempt` already has, or from `task_dir / "spec.md"`).
3. `Queue.finish`: on success, also store `task["sha"]` and `task["risk"]` from the outcome. A later failed attempt or a retry control leaves them; a new successful attempt replaces them.
4. Never write a `review` field here. The queue must not mark anything approved: approvals come from a reviewer.

Create tests/aiplatform/test_sf1_review_fields.py. Import the module as tests/aiplatform/test_local_queue.py does. Do not run git or Docker: monkeypatch `task_queue.sh` and `subprocess.run` where needed. Tests:
- `publish` returns the stubbed commit id when every step succeeds, and `(False, "failed: rev-parse", "")` when rev-parse fails.
- The success outcome carries `sha` and `risk`; risk `"R2"` stays `"R2"`, a missing or unknown risk becomes `"R1"`.
- `finish` with a success outcome stores `sha` and `risk` on the task and they appear in the written `status.json`; no task in `status.json` has a `review` key after `finish`.
- A failed outcome after a success keeps the earlier `sha`.
- `integrator.ready` on the written `status.json` returns no task (because no `review` is set), but returns the task once a test sets `review: "approve"` on it, with `sha` and `risk` filled from the queue. Import integrator the same way (it is in scripts/local-coder).

## Read only these
- `sed -n '/^def publish(/,/^class AttemptFailed/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def finish(/,/    def write_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def ready(/,/^def pr_text(/p' scripts/local-coder/integrator.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
