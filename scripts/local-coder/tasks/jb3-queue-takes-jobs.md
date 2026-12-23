---
id: jb3-queue-takes-jobs
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
gates: [done:ob5-queue-collects, done:jb2-collect-jobs]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - scripts/local-coder/com.aiplatform.local-queue.plist
  - tests/aiplatform/test_jb3_queue_takes_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_jb3_queue_takes_jobs.py tests/aiplatform/test_ob5_queue_collects.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_jb3_queue_takes_jobs.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_jb3_queue_takes_jobs.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: collect Brain's jobs on every pass

## Goal
Nothing calls `job_requests.collect_jobs` yet. Do for it what ob5 did for `outbox.collect`:
1. In scripts/local-coder/task_queue.py import `job_requests` beside `outbox`. Add `JOB_OUTBOX_DIR = Path(os.environ.get("AIPLATFORM_JOB_OUTBOX", job_requests.JOB_OUTBOX))` after `OUTBOX_DIR`. Give `Queue.__init__` a last parameter `job_outbox_dir: Path | None = None`, kept and documented like `outbox_dir`. Only `main` passes `JOB_OUTBOX_DIR`, for `run` and not for `status`.
2. Add a private function `_collect_jobs(q: Queue) -> None`: it returns at once when `q.job_outbox_dir` is None. Otherwise `waiting` is the number of tasks whose id fully matches `job_requests.JOB_ID` and whose state is `pending` or `running`; pass each line of `job_requests.collect_jobs(q.job_outbox_dir, q.root / "inbox", waiting)` to `q.log`. An `OSError` or `ValueError` is logged as `job outbox: failed` with no other text.
3. In `supervise`, call it just before `q.ingest()`, after the outbox call.
4. In scripts/local-coder/com.aiplatform.local-queue.plist add `<string>/var/aiplatform/job-requests</string>` at the end of `WatchPaths`.

## Tests
Create tests/aiplatform/test_jb3_queue_takes_jobs.py in the style of tests/aiplatform/test_ob5_queue_collects.py.
- One waiting job: after a pass the task `<id>` exists with job `summarize`, data class `internal`, priority 2 and persona `po-1-atlas`, and it is not blocked.
- A Queue without `job_outbox_dir` never calls `collect_jobs`.
- With 20 pending tasks named like Brain's jobs a new one stays in the outbox; 20 done ones or 20 ordinary pending tasks don't count.
- `collect_jobs` raising OSError is logged without its text and a ready task still runs.
- The plist parses with plistlib and WatchPaths holds both outbox folders.

## Read only these
- `grep -n 'outbox\|OUTBOX' scripts/local-coder/task_queue.py`
- `sed -n '/^def _collect_decisions/,/^def /p' scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise/,/^def main/p' scripts/local-coder/task_queue.py`
- `cat scripts/local-coder/com.aiplatform.local-queue.plist`
- `cat tests/aiplatform/test_ob5_queue_collects.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
