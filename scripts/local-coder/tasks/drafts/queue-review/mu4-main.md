---
id: mu4-main
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
gates: [queue-fix-merged, done:dc4-red-check, done:vd2-probe-module, done:rj3-rework-spec, done:mu4-main]
depends_on: [rj3-rework-spec]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_review_verdict.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_review_verdict.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_review_verdict.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_review_verdict.py
---
# Review verdict parsing and outcome application in `attempt()`

## Goal
Write the body of `attempt()` in `scripts/local-coder/task_queue.py` to handle review tasks:
when a task has `job: review`, parse `review/verdict.md` with `verdict.parse_verdict`, run its
probes in the sandbox with `verdict.probe_module`, and apply `review_job.outcome`: approve ->
set the code task's `review` field to `approve`; rework -> write `review_job.rework_spec` to
the inbox; park -> block with the note. This is the factory's own quality gate (spec v2 9.3.1
step 8, decision 259).

## Read only these
- `sed -n '/^def attempt(/,/^def execute(/p' scripts/local-coder/task_queue.py` (the attempt function).
- `sed -n '/^def parse_verdict(/,/^def probe_module(/p' scripts/local-coder/verdict.py` (parse_verdict).
- `sed -n '/^def probe_module(/,/^def blocks(/p' scripts/local-coder/verdict.py` (probe_module).
- `sed -n '/^def outcome(/,/^def /p' scripts/local-coder/review_job.py` (outcome).
- `sed -n '/^def rework_spec(/,/^def outcome(/p' scripts/local-coder/review_job.py` (rework_spec).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each each function you write, remove only
  the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another
  function in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- In `attempt()`: when the task's `job` is `"review"`, read `review/verdict.md` from the
  task's directory, parse it with `verdict.parse_verdict(text)`, write the probes module
  with `verdict.probe_module(verdict.probes)` to a temp file, run the probes in the sandbox
  using `sh()` with the test command from the review task's spec, count probe failures,
  call `review_job.outcome(verdict, probe_failures, error, rounds)` to get the outcome dict.
- If outcome is `"approve"`: set the original code task's `review` field to `"approve"` and
  return `{"ok": True, "branch": task.get("branch", ""), "note": "approved"}`.
- If outcome is `"rework"`: write `review_job.rework_spec(spec_text, findings, probe_failures)`
  to the inbox as a new task and return `{"ok": True, "note": "rework written"}`.
- If outcome is `"park"`: raise `AttemptFailed(note, final=True)`.
- Import `verdict` and `review_job` lazily inside the function.

## Tests to write
Build the test file `tests/aiplatform/test_queue_review_verdict.py`. 1. A review task with an
approve verdict returns `ok: True` and sets the code task's `review` field to `"approve"`.
2. A review task with a changes verdict and blocking findings writes a rework spec to the
inbox. 3. A review task with a park outcome raises `AttemptFailed` with `final=True`.
4. Probe failures are counted correctly. 5. The rework spec has the correct `id` with
`-rw` suffix. 6. An invalid verdict raises `VerdictError`.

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
