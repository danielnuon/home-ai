---
id: lv6-schedule-events
kind: feature
risk: R1
priority: 35
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - src/control_center/schedule_watch.py
  - tests/control_center/test_schedule_watch.py
checks:
  - python -m pytest -q tests/control_center/test_schedule_watch.py
  - ruff check src/control_center/schedule_watch.py tests/control_center/test_schedule_watch.py
  - ruff format --check src/control_center/schedule_watch.py tests/control_center/test_schedule_watch.py
  - pydoclint src/control_center/schedule_watch.py
---
# Notice when a scheduled job starts or ends

## Goal
Brain's pages refresh on `changed` events, but nothing says when a scheduled job (the daily brief, a
backup) starts or ends by itself. Create the new file `src/control_center/schedule_watch.py`. The
reviewer starts it in app.py; do not edit app.py.

## Read only these
- `sed -n 85,108p src/control_center/app.py` (`watch_updates`, the pattern)
- `sed -n 385,412p src/control_center/contract/status.py` (`Job`, `ScheduleOverview`)
- `sed -n 44,57p src/control_center/backends/ops/engine.py` (a running job's `last_run`)

## Do
1. `running_jobs(overview: ScheduleOverview) -> frozenset[str]`: ids of the jobs whose
   `last_run.status` is `"in_progress"`.
2. `async def watch_schedule(read: Callable[[], ScheduleOverview], changed: Callable[[str], None],
   seconds: float = 15.0) -> None`: loop for ever. Each round, call `read` in a thread with
   `asyncio.to_thread` (it talks to a socket and must not block the server), and when the set of
   running jobs differs from the last successful read, call `changed("schedule")`. Then sleep
   `seconds`. The first successful read only sets the starting point.
3. A `read` that raises any `Exception` counts as no answer: keep the last set and carry on.
   Cancellation must still end the loop.

## Edge cases (as tests; use `asyncio.run`, `seconds=0` and a fake `read` that ends the loop by
raising `asyncio.CancelledError` from its last call)
- no running job, then one, then none: exactly two events;
- the same running set three times: no event;
- one job ends as another starts between two reads: one event;
- a read that raises between two equal sets: no event; between two different sets: one event;
- the first read raises and the second finds a running job: no event;
- `running_jobs` ignores paused, failed and never-run jobs.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
