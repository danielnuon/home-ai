---
id: q1b2-queue-recovery-tests
kind: tests
priority: 21
depends_on: [q1b1-queue-order-tests]
allowed_paths:
  - tests/aiplatform/test_local_queue_scheduling.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue_scheduling.py
  - ruff check tests/aiplatform/test_local_queue_scheduling.py
  - ruff format --check tests/aiplatform/test_local_queue_scheduling.py
---
# Test the local task queue's crash recovery and supervisor loop

## Goal
`tests/aiplatform/test_local_queue_scheduling.py` tests the queue's ordering and retries
(decision 230). Add tests for crash recovery and the supervisor loop with a fake runner. Do not
change the module or the existing tests.

## How to work
- Read the existing test file's first 40 lines (its helpers `make` and `set_state`), then in
  `scripts/local-coder/task_queue.py` only `Queue.recover`, `collect` and `supervise`, found
  with `grep -n` then `sed -n`. Nothing else.
- Append about 5 short tests at the end of the file, then run pytest.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Append this helper after the existing tests, exactly:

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
- `recover(alive=lambda pid: False)` turns a `running` task (`pid=999999`) into `pending`
  with `interrupts == 1` and `pid is None`; three recoveries in a row (set it `running` again
  before each) leave it `blocked`.
- `recover` leaves `pending`, `review` and `done` tasks unchanged.
- `tq.supervise(q, 2, fake_runner(set(), calls), idle_poll_s=0.01)` on
  `make(tmp_path, a="", b="depends_on: [a]\n")` records `("a", "origin/main", 1)` then
  `("b", "refs/heads/local/a", 1)`, and both end in `review`.
- With `fail={"c"}` and tasks `c` and `d`, `c` runs twice (attempts 1 and 2) and ends
  `blocked`; `d` ends `review`.
- `supervise` on an empty queue returns at once and writes `status.json`.

## Do not
Change `task_queue.py`, the existing tests or helpers. No real git, Docker or model calls.

## Done when
Every command under `checks` passes.
