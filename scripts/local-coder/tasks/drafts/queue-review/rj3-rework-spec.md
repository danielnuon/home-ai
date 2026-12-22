---
id: rj3-rework-spec
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
gates: [queue-fix-merged, done:dc4-red-check, done:vd2-probe-module, done:rj3-rework-spec, done:mu4-main]
depends_on: [vd2-probe-module]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_review_job.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_review_job.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_review_job.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_review_job.py
---
# Review task creation in `finish()` and review outcome handling

## Goal
Write the body of `finish()` in `scripts/local-coder/task_queue.py` to write a review task
with `review_job.review_spec` when a code task's checks pass and it reaches the `review` state.
Also write a new function `review_outcome` that, when a review task finishes, parses
`review/verdict.md` with `verdict.parse_verdict`, runs its probes in the sandbox with
`verdict.probe_module`, and applies `review_job.outcome`: approve -> set the code task's
`review` field to `approve`; rework -> write `review_job.rework_spec` to the inbox; park ->
block with the note. This is the factory's own quality gate (spec v2 9.3.1 step 8, decision 259).

## Read only these
- `sed -n '/^    def finish(/,/^    def write_status(/p' scripts/local-coder/task_queue.py` (the finish method).
- `sed -n '/^def review_spec(/,/^def rework_spec(/p' scripts/local-coder/review_job.py` (review_spec).
- `sed -n '/^def rework_spec(/,/^def outcome(/p' scripts/local-coder/review_job.py` (rework_spec).
- `sed -n '/^def outcome(/,/^def /p' scripts/local-coder/review_job.py` (outcome).
- `sed -n '/^def parse_verdict(/,/^def probe_module(/p' scripts/local-coder/verdict.py` (parse_verdict).
- `sed -n '/^def probe_module(/,/^def blocks(/p' scripts/local-coder/verdict.py` (probe_module).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- In `finish()`: after setting `state="review"` for a successful code task, if the task's
  `job` is `"code"`, write a review task to the inbox using `review_job.review_spec(task["id"],
  outcome["branch"], task.get("title", task["id"]), spec_body, outcome.get("note", ""))`.
  The spec_body is read from `tasks/<id>.md` (the spec without front matter).
- Write `review_outcome(task, outcome, q)` that:
  1. Reads `review/verdict.md` from the task's directory.
  2. Parses it with `verdict.parse_verdict(text)`.
  3. Writes the probes module with `verdict.probe_module(verdict.probes)` to a temp file.
  4. Runs the probes in the sandbox (use `sh()` with the test command from the review task's spec).
  5. Counts probe failures.
  6. Calls `review_job.outcome(verdict, probe_failures, error, rounds)` to get the outcome dict.
  7. If outcome is `"approve"`: set the original code task's `review` field to `"approve"`.
  8. If outcome is `"rework"`: write `review_job.rework_spec(spec_text, findings, probe_failures)`
     to the inbox as a new task.
  9. If outcome is `"park"`: block the task with the note from the outcome.
- Import `review_job` and `verdict` lazily inside the functions.

## Tests to write
Build the test file `tests/aiplatform/test_queue_review_job.py`. 1. `finish()` writes a review
task to the inbox when a code task passes. 2. The review task has `job: review` and
`persona: qa-3-redline`. 3. `review_outcome()` with an approve verdict sets the code task's
`review` field to `"approve"`. 4. `review_outcome()` with a changes verdict and blocking
findings writes a rework spec to the inbox. 5. `review_outcome()` with a park outcome blocks
the task. 6. Probe failures are counted correctly.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = tq
_SPEC.loader.exec_module(tq)
```

## Done when
Every command under `checks` passes.
