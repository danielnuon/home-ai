---
id: lv6b-watch-waits
kind: fix
risk: R1
priority: 35
steps: 50
minutes: 30
data_class: public
depends_on: [lv6-schedule-events]
allowed_paths:
  - src/control_center/schedule_watch.py
  - tests/control_center/test_schedule_watch.py
checks:
  - python -m pytest -q tests/control_center/test_schedule_watch.py
  - ruff check src/control_center/schedule_watch.py tests/control_center/test_schedule_watch.py
  - ruff format --check src/control_center/schedule_watch.py tests/control_center/test_schedule_watch.py
  - pydoclint src/control_center/schedule_watch.py
---
# The schedule watcher must wait after a failed read

## Finding from review
In `watch_schedule`, a read that fails runs `continue` before the sleep. While the scheduler's socket
is down, the loop then reads again at once, for ever, and uses a whole processor core.

## Read only these
- `sed -n 1,52p src/control_center/schedule_watch.py`
- `grep -n "def test_first_read_raises" -B2 -A14 tests/control_center/test_schedule_watch.py`

## Do
1. schedule_watch.py: sleep `seconds` after every round, also after a failed read. A failed read
   still keeps the last set and reports nothing.
2. `running_jobs`: stop skipping paused jobs. A job that was paused while it runs is still running,
   and Jobs shows it. Correct its docstring.
3. The tests that say paused jobs are ignored (`test_ignores_paused` and
   `test_running_jobs_ignores_non_in_progress`): a paused job that is `in_progress` is now returned.
   Rename the first to `test_paused_but_running_counts`.

## New test
Replace `asyncio.sleep` in the module with a fake that records its argument (`monkeypatch.setattr`
on `control_center.schedule_watch.asyncio.sleep`, an async function). With `seconds=7` and reads
that raise twice, then succeed once, then raise `asyncio.CancelledError`: three sleeps of 7.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
