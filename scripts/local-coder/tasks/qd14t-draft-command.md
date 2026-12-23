---
id: qd14t-draft-command
kind: tests
risk: R0
priority: 4
steps: 35
minutes: 30
data_class: public
depends_on: [qd13-job-output-bytes]
allowed_paths:
  - tests/aiplatform/test_draft_command.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_command.py
  - ruff check tests/aiplatform/test_draft_command.py
  - ruff format --check tests/aiplatform/test_draft_command.py
---
# Test exactly how a draft job is started

## Goal
Mutation checks showed that no test notices when the draft job's command, environment or time limit changes, or when the queue stops sending draft jobs to `draft_attempt`. Create `tests/aiplatform/test_draft_command.py`. Change no other file; the code already works.

## Read only these
- `grep -n "^def draft_attempt\|^def attempt(" scripts/local-coder/task_queue.py`, then only those two functions
- `sed -n 1,75p tests/aiplatform/test_local_queue_draft_jobs.py`

## Do
Import `make`, `tq` and `_completed_process` from tests.aiplatform.test_local_queue_draft_jobs.
1. `test_draft_job_command`: make a task with `make(tmp_path, a="job: draft\n")` and set `task["minutes"] = 7`. With monkeypatch, set the environment variable PATH to `/fake/bin` and patch `tq.shim.worker_up` to return True, `tq.shim.start_shim` to return `(MagicMock(), "test-key", 12345)`, and `tq.subprocess.run` with a Mock returning `_completed_process()`. Call `tq.draft_attempt`. Assert, from the Mock's one call:
   - the command equals `[tq.shim.PLATFORM_PY, "-I", "-m", "aiplatform.jobs", "--spec", str(q.root / "tasks" / "a.md"), "--model-url", "http://127.0.0.1:12345"]`
   - `env` equals `{"PATH": "/fake/bin", "AIPLATFORM_SHIM_KEY": "test-key"}`
   - `timeout` equals 420, `capture_output` is True and `text` is True
   - the log file's whole text is `"job finished with exit status 0\n"`
2. `test_attempt_sends_jobs_to_the_right_runner`, parametrized over draft, triage, summarize and code: patch `tq.draft_attempt` and `tq._run_code_path` with Mocks returning different dicts. `tq.attempt({"id": "a", "job": job}, "base", q, log, {})` returns the draft Mock's dict for the first three and the code Mock's dict for code, and the other Mock is not called. A task without a `job` key goes to the code Mock.
3. `test_restricted_job_is_refused_for_good`: a task made with `data_class: restricted` raises `tq.AttemptFailed` with `final` True, and `tq.shim.worker_up`, patched with a Mock, is not called.

## Done when
Every check passes in /work.
