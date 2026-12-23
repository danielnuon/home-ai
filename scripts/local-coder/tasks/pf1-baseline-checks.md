---
id: pf1-baseline-checks
kind: feature
risk: R2
priority: 2
steps: 90
minutes: 50
data_class: public
gates: [done:ty1-queue-types]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_pf1_baseline_checks.py
checks:
  - python -m pytest -q tests/aiplatform/test_pf1_baseline_checks.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_self_help.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_pf1_baseline_checks.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_pf1_baseline_checks.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: refuse a task whose lint or type check already fails before any change

## Goal
Several tasks used whole attempts on a mypy check that already failed on main, on code the task never touched. Before a task's first attempt, run its lint and type checks on the unchanged starting code. If one fails there, block the task at once with that check's name, so a person fixes main or the spec, instead of spending agent time. Tests (pytest) are never run here: a spec's new tests are meant to fail before the change. Change only scripts/local-coder/task_queue.py. This file is protected: an independent reviewer reads every line.

```python
BASELINE_TOOLS = ("ruff", "mypy", "pydoclint")
"""Checks whose result can't depend on the task's own work when every file they name exists."""
```

1. `baseline_checks(checks: list[str], exists: Callable[[str], bool]) -> list[str]`: the checks, in order, whose command (split with `shlex.split`; a leading `python -m` is skipped) starts with a tool in `BASELINE_TOOLS`, and whose every argument that does not start with `-` and contains `/` or ends with `.py` passes `exists(arg)`. A check that names a file the task will create is left out. A check `shlex` can't split is left out.
2. `preflight(task: Task, base: str, q: Queue, log: Path) -> tuple[bool, str]`: clone `REPO` into `q.root / "preflight" / task["id"] / "repo"` exactly the way `verify` clones (no hardlinks, no checkout, then a detached checkout of `base`). Take `checks` from the task's spec (as `verify` reads them, from `attempt_spec(task, q)`). Run each of `baseline_checks(checks, lambda p: (clone / p).exists())` with `run_contained(run, check_dir, task["class"], check, log)`, with `run` imported as `verify` does. The first failure returns `(False, f"check fails before any change: {check} ({why})")`. All passing returns `(True, f"{n} baseline checks passed")`. Remove the `preflight/<id>` folder in a `finally`. A clone or checkout failure returns `(True, "baseline skipped: clone failed")`: that is infra, not the task's fault, and the normal run will show it.
3. In `_run_code_path`, right after the fetch of main and before `run_agent`: when `task["attempts"] == 1` and `not task.get("baseline_ok")`, call `preflight`. On failure, raise `AttemptFailed(note, final=True, feedback="")`. On success, set `task["baseline_ok"] = True` so a retry doesn't run it again.

Create tests/aiplatform/test_pf1_baseline_checks.py. Import the module as tests/aiplatform/test_local_queue_self_help.py does. Never run docker or git: test `baseline_checks` directly, and test `preflight` with `monkeypatch` on `tq.sh` (returns 0), `tq.run_contained` (canned results by check) and `tq.attempt_spec` (a tmp spec file). Also insert a fake `run` module into `sys.modules`. Tests:
- `baseline_checks`: keeps `ruff check a/x.py` and `mypy --follow-imports=silent a/x.py` when the file exists; drops `python -m pytest -q tests/t.py`; drops `ruff check new/y.py` when that file is missing; keeps `python -m mypy a/x.py`; drops a check with an unclosed quote; keeps the order.
- `preflight`: the first failing check gives False and a note naming it; all passing gives True; no baseline checks gives True with "0 baseline checks passed"; the preflight folder is gone afterwards.
- `_run_code_path` is too large to test here. Instead, test a small helper `_needs_preflight(task) -> bool` (True only for attempt 1 without `baseline_ok`), which `_run_code_path` calls.

## Read only these
- `sed -n '/^def verify(/,/^def publish(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def _run_code_path(/,/^def attempt(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def attempt_spec(/,+12p' scripts/local-coder/task_queue.py`
- `sed -n 1,40p tests/aiplatform/test_local_queue_self_help.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
