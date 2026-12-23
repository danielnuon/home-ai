---
id: su1b-drain-restart
kind: feature
risk: R2
priority: 2
steps: 100
minutes: 55
data_class: public
gates: [done:ty1-queue-types]
depends_on: [su1a-update-checks]
replaces: [su1-self-update]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_su1b_drain_restart.py
checks:
  - python -m pytest -q tests/aiplatform/test_su1b_drain_restart.py tests/aiplatform/test_su1a_update_checks.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_su1b_drain_restart.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_su1b_drain_restart.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: drain and restart when queue code changed on main

## Goal
Second half of a split. `UPDATE_CHECK_S`, `queue_code_update`, `main_ci_green` and `update_ready` already exist in scripts/local-coder/task_queue.py (su1a): do not change them. Make a busy supervisor drain and exit by itself when `update_check()` returns a sha, so the LaunchAgent starts it again on the new code. Change only `supervise` and `main`, plus one or two small private helpers. This file is protected: an independent reviewer reads every line.

1. `supervise(q, workers, runner, idle_poll_s=10, *, update_check: Callable[[], str | None] = lambda: None)`: keep the current loop, and add:
   - Call `update_check()` at most every `UPDATE_CHECK_S` seconds (monotonic clock; the first call happens on the first loop pass after `UPDATE_CHECK_S` seconds, not at start), and only while not already draining.
   - When it returns a sha: set draining, and log `f"queue code changed on main ({sha[:12]}); finishing running tasks, then restarting"` with `q.log`.
   - While draining, claim no new task, but keep ingesting, applying controls and collecting finished tasks.
   - When draining and nothing is running: `q.write_status()`, log `"exiting to pick up new queue code"`, touch `q.root / "control" / "supervisor.restart"` (the LaunchAgent watches that folder, so it starts the supervisor again at once; the next supervisor deletes the unknown control file as it does today), and return.
   - Without an update, behaviour is unchanged: return when nothing is running or ready.
2. `main`: pass `update_check=lambda: update_ready(HERE.parent.parent)` to `supervise`.

Why this cannot loop: the restarted supervisor runs the code at `origin/main`, so `queue_code_update` returns None until the next merge. A new supervisor that fails to start is retried by the LaunchAgent only on its 15-minute interval or the next inbox or control file, never in a tight loop.


Keep `supervise` flat: the linter refuses more nested blocks than it has today (an earlier attempt spent its whole time on that). Do it this way:
- Keep the update state in two locals (`draining: str | None = None`, `last_check = time.monotonic()`), and put the timing check in a helper `_poll_update(q, update_check, last_check, draining) -> tuple[float, str | None]` that returns the new `last_check` and `draining` and does the logging.
- Claim with `for task in ([] if draining else ready[: workers - len(running)]):`, so draining adds no `if` level.
- Replace the end of the loop with `if not running: _finish(q, draining); return`, where `_finish` writes status and, only when draining, logs and touches `control/supervisor.restart`.

Create tests/aiplatform/test_su1b_drain_restart.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (read its first 60 lines to see how it builds a `Queue` in `tmp_path` and runs `supervise` with a fake runner). Never use the network or git: monkeypatch `subprocess.run` with a fake that returns canned results by command, and pass `fetch` fakes to `main_ci_green`. Tests:
- `supervise` with a fake clock (monkeypatch `time.monotonic` and `time.sleep`) and a runner whose first task is still running when the update arrives: no task is claimed after the update, the running one is collected, `control/supervisor.restart` exists afterwards, and the log has both messages.
- `update_check` is not called before `UPDATE_CHECK_S` has passed, and not called again while draining.
- With `update_check` returning None, `supervise` behaves as before: it runs ready tasks and returns when none is left, and writes no `supervisor.restart`.

## Read only these
- `sed -n '/^UPDATE_CHECK_S/,/^def update_ready/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise(/,/^if __name__/p' scripts/local-coder/task_queue.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
