---
id: pc1c-public-push-only
replaces: [pc1b-public-push-only]
gates: [done:ty1-queue-types]
kind: fix
risk: R2
priority: 1
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/spec_check.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_pc1_public_push_only.py
  - tests/aiplatform/test_local_queue_metrics.py
checks:
  - python -m pytest -q tests/aiplatform/test_pc1_public_push_only.py tests/aiplatform/test_local_queue_self_help.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_local_queue_scheduling.py tests/control_center/test_local_queue.py
  - ruff check scripts/local-coder/spec_check.py scripts/local-coder/task_queue.py tests/aiplatform/test_pc1_public_push_only.py
  - ruff format --check scripts/local-coder/spec_check.py scripts/local-coder/task_queue.py tests/aiplatform/test_pc1_public_push_only.py
  - mypy --follow-imports=silent scripts/local-coder/spec_check.py scripts/local-coder/task_queue.py
---
# Queue: only public code jobs may be queued or pushed (revised)

## Goal
A code job's branch is pushed to origin, which is a public repository, and its commit message carries the task id and title. Nothing checks the job's data class first: `publish` in scripts/local-coder/task_queue.py pushes whatever passed its checks, and a spec without `data_class:` is stored as `public` by default. Close this in two places. Both files are protected: an independent reviewer reads every line.

1. Arrival, in scripts/local-coder/spec_check.py `problems`: for a code job (`_code_job(lines)` true) whose front matter HAS a `data_class` key, add the problem `"a code job must be data_class: public (its branch is pushed to a public repository)"` unless the value is exactly `public` (after stripping spaces and one pair of surrounding quotes). `internal`, `restricted`, `Public`, an empty value or anything else is a problem. A code job with no `data_class` key is not refused: 165 specs on main predate the field, and the queue stores a missing class as `public` for code jobs (code in this repository is public). Update the docstring's "Checked:" sentence to name this check. Do not change other checks.
2. Push, in scripts/local-coder/task_queue.py `publish`: before any git command, if `task.get("data_class") != "public"` (a missing key counts as not public), return `(False, "refused: only public code jobs are pushed")` without running anything. That refusal must block the task at once rather than retry. `_run_code_path` is already at the linter's complexity limit (an earlier attempt spent its whole time on that), so do not add a branch to it. Add a helper `_publish_or_fail(task: Task, result: dict[str, Any], log: Path) -> str` that calls `publish`, returns the branch on success, raises `AttemptFailed(where, final=True)` when the note is the refusal, and raises `AttemptFailed(where, infra=True)` for any other failure. Replace the three lines in `_run_code_path` that call `publish` and raise with `where = _publish_or_fail(task, result, log)`.
3. Do not change `new_task`'s default: a draft or other non-code job keeps its own rules. Do not touch any other function.

In tests/aiplatform/test_local_queue_metrics.py, `test_successful_outcome_writes_review_line` queues a code job with `data_class: restricted`, which arrival now refuses: change that spec to `job: draft` (keep the persona and class), so the test still checks a restricted job's metrics line. Change nothing else in that file.

Create tests/aiplatform/test_pc1_public_push_only.py. Import the modules the way tests/aiplatform/test_local_queue_self_help.py does (read its first 40 lines: it reaches spec_check as `tq.spec_check`). Never run git: monkeypatch `tq.sh` with a fake that records calls. Tests:
- `problems` on a minimal valid code spec with `data_class: public` has no data-class problem; with `data_class: "public"` (quoted) none either.
- `data_class: internal`, `data_class: restricted`, `data_class: Public` and `data_class:` (empty) each give exactly the new problem text once; a code spec with no `data_class` line gets no data-class problem.
- A spec with `job: draft` and `data_class: internal` gets no data-class problem.
- `publish` with `data_class` `"internal"`, `"restricted"`, `"unknown"` or missing returns `(False, "refused: only public code jobs are pushed")` and the fake `sh` was never called.
- `publish` with `"public"` calls `sh` (stub it to return 0) and returns `(True, "local/<id>")`.
- `_publish_or_fail` with an internal task raises `AttemptFailed` with `final=True` and `infra=False`; with a public task whose push fails (fake `sh` returns 1) it raises with `infra=True`; with a public task that pushes it returns `"local/<id>"`.

## Read only these
- `sed -n '/^def _code_job(/,/^def read_lines(/p' scripts/local-coder/spec_check.py`
- `sed -n '/^def publish(/,/^class AttemptFailed/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def _run_code_path(/,/^def execute(/p' scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue_self_help.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
