---
id: q1b-queue-scheduling-tests
kind: tests
priority: 20
depends_on: [q1a-queue-intake-tests]
allowed_paths:
  - tests/aiplatform/test_local_queue.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue.py
  - ruff check tests/aiplatform/test_local_queue.py
  - ruff format --check tests/aiplatform/test_local_queue.py
---
# Test the local task queue's scheduling, retries and recovery

## Goal
`tests/aiplatform/test_local_queue.py` already tests intake, controls and status of
`scripts/local-coder/task_queue.py` (decision 230). Add tests for dependency order, retries,
the blocked state, crash recovery and the supervisor loop with a fake runner. Do not change the
module or the existing tests.

## How to work
- Read the existing test file first, then in `task_queue.py` only `Queue.recover`,
  `waiting_reason`, `eligible`, `base_for`, `claim`, `finish`, `collect` and `supervise`.
- Append the new tests at the end of the file, in two parts, running pytest after each. Reuse
  its `spec` and `queue_with` helpers. About 10 short tests.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Add this helper after the existing ones, exactly:

```python
def fake_runner(fail: set[str], calls: list[tuple[str, str, int]]) -> Any:
    """A runner that records (id, base, attempt) and fails the ids in ``fail``."""

    def run(task: dict[str, Any], base: str, q: Any) -> dict[str, Any]:
        calls.append((task["id"], base, task["attempts"]))
        if task["id"] in fail:
            return {"ok": False, "note": "agent ended LimitsExceeded"}
        return {"ok": True, "branch": f"local/{task['id']}", "note": "checks passed"}

    return run
```

Cover:
- `eligible()` orders by priority, then by `created`: tasks `a` (priority 30) and `b`
  (priority 10) give `["b", "a"]`.
- A task whose dependency is `pending` is not eligible, and `waiting_reason` mentions the
  dependency id; once the dependency is `review` it is eligible; an unknown dependency id gives a
  reason containing `"unknown dependency"`.
- Two dependencies both in `review` keep the task waiting (reason contains `"more than one"`).
- `base_for` gives `"refs/heads/local/a"` when dependency `a` is in review with
  `branch = "local/a"`, and `"origin/main"` when it is `done`.
- `finish` with a failing outcome after `claim` sets `pending` on attempt 1 of 2, and
  `blocked` with the outcome's note on attempt 2.
- `finish` with `{"ok": False, "infra": True, "note": "docker down"}` leaves attempts
  unchanged after the claim is undone (attempts back to 0), sets `pending` and a `not_before`
  in the future, so `eligible()` is empty.
- `recover` with `alive=lambda pid: False` turns a `running` task (pid 999999) into `pending`
  with `interrupts == 1`; after three such recoveries it is `blocked`.
- `supervise(q, 2, fake_runner(set(), calls), idle_poll_s=0.01)` with `a` and `b`
  (`depends_on: [a]`) runs `a` on `"origin/main"` then `b` on `"refs/heads/local/a"`, and both
  end in `review`.
- `supervise` with `fail={"c"}` runs `c` twice (attempts 1 and 2) and leaves it `blocked`,
  while an independent task still ends in `review`.
- `supervise` on an empty queue returns at once and writes `status.json`.

## Edge cases
No catalog file in `docs/quality/edge-cases/` covers queues; the cases above are the list.

## Do not
Change `task_queue.py` or the existing tests and helpers. No real git, Docker or model calls.

## Done when
Every command under `checks` passes.
