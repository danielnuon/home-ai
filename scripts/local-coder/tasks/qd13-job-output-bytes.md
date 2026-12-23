---
id: qd13-job-output-bytes
kind: fix
risk: R2
priority: 4
steps: 35
minutes: 30
data_class: public
depends_on: [qd12-draft-spec-identity]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_draft_output_bytes.py
checks:
  - python -m pytest -q tests/aiplatform/test_draft_output_bytes.py tests/aiplatform/test_draft_reply_checks.py tests/aiplatform/test_local_queue_draft_jobs.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_draft_output_bytes.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_draft_output_bytes.py
---
# Keep a job's undecodable output out of the task note

## Goal
`draft_attempt` runs the job with `subprocess.run(..., text=True)`. If the job writes a byte that is not UTF-8, Python raises UnicodeDecodeError, whose text quotes the job's whole output. `execute` then saves that text as the task's note, so private words reach the queue. It also counts as an infrastructure fault, so the job retries without limit.

## Read only these
- `grep -n "^def draft_attempt" scripts/local-coder/task_queue.py`, then only that function
- `sed -n 1,50p tests/aiplatform/test_local_queue_draft_jobs.py`

## Do
1. In `draft_attempt`, add `encoding="utf-8", errors="replace"` to the `subprocess.run` call. Change nothing else in the module.
2. Create tests/aiplatform/test_draft_output_bytes.py. Import `make` and `tq` from tests.aiplatform.test_local_queue_draft_jobs. Save `real_run = subprocess.run` first, then patch `tq.shim.worker_up` to return True, `tq.shim.start_shim` to return `(MagicMock(), "k", 1)`, and `tq.subprocess.run` with a function `fake(cmd, **kwargs)` that returns `real_run([sys.executable, "-c", code], **kwargs)`, so a real process produces real bytes.
   - Stderr bytes: `code` writes `b"FAKE_MARKER \xff"` to `sys.stderr.buffer` and prints the JSON reply `{"ok": true, "draft": "drafts/2026-01-02-draft-a.md", "cls": "public"}`. With `task = q.claim(q.load("a"))`, `tq.execute(task, "", q)` returns `ok` True.
   - Stdout bytes: `code` writes `b"FAKE_MARKER \xff"` to `sys.stdout.buffer`. `tq.execute` returns `ok` False, `infra` False and the note `"job gave no result"`.
   - In both tests, `FAKE_MARKER` is not in `json.dumps(outcome)` and not in any file under tmp_path (read files as bytes).

## Done when
Every check passes in /work.
