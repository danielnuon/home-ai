---
id: qd1-queue-draft-jobs
kind: feature
priority: 42
steps: 110
minutes: 55
data_class: public
allowed_paths:
  - scripts/local-coder/shim.py
  - scripts/local-coder/run.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_local_queue_draft_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_local_queue_draft_jobs.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py
  - ruff check scripts/local-coder tests/aiplatform/test_local_queue_draft_jobs.py
  - '! grep -nE "^(import litellm|from minisweagent)" scripts/local-coder/shim.py'
---
# Queue: run draft, triage and summarize jobs with the job entry

## Goal
Today the queue sends every task to `run.py` (the coding agent). A spec whose `job:` is not
`code` must instead run `python -m aiplatform.jobs` (the non-code job entry) and its result is a
draft note, not a branch.

## Read only these
- `sed -n 55,131p scripts/local-coder/run.py` (constants, `worker_up`, `free_port`, `start_shim`)
- `sed -n 920,970p scripts/local-coder/task_queue.py` (`AttemptFailed`, `attempt`, `execute`)
- `sed -n 398,407p scripts/local-coder/task_queue.py` (`Queue.finish`, success branch)
- `grep -n "def last_json" -A12 scripts/local-coder/task_queue.py`
- `grep -n "MODEL_KEY_ENV\|def main" src/aiplatform/jobs/__main__.py`

## What to change
1. **New `scripts/local-coder/shim.py`** (stdlib only; starts with a docstring saying what it is
   for): move `PLATFORM_PY`, `WORKER_TOKEN`, `SHIM_PORT`, `worker_up`, `free_port` and
   `start_shim` here from `run.py`. In `shim.py`, `start_shim` raises `RuntimeError(<message>)`
   where it used to call `sys.exit`. `run.py` imports them from `shim` and keeps its behaviour:
   where it called `start_shim`, catch `RuntimeError` and `sys.exit(str(err))`.
2. **`task_queue.py`**: `import shim` next to `import run_export`. In `attempt`, before the git
   fetch: `if task.get("job", "code") != "code": return draft_attempt(task, q, log)`.
3. **`draft_attempt(task, q, log) -> Outcome`** (new function, with a docstring):
   - `data_class` not `public` or `internal`: `AttemptFailed("restricted jobs are not run by
     the queue yet", final=True)`.
   - `not shim.worker_up()`: `AttemptFailed("the MLX worker is not up", infra=True)`.
   - Start the shim (`shim.start_shim(log.with_suffix(".shim.log"))`; `RuntimeError` becomes
     `AttemptFailed(str(err), infra=True)`); in a `finally`, `proc.terminate()`.
   - Run `[shim.PLATFORM_PY, "-I", "-m", "aiplatform.jobs", "--spec",
     str(q.root / "tasks" / f"{task['id']}.md"), "--model-url", f"http://127.0.0.1:{port}"]`
     with `subprocess.run(..., capture_output=True, text=True, timeout=task["minutes"] * 60,
     env={"PATH": os.environ.get("PATH", ""), "AIPLATFORM_SHIM_KEY": key})`. Timeout:
     `AttemptFailed("job timed out")`.
   - `last_json(stdout)`: None -> `AttemptFailed("job gave no result")`; `ok` false ->
     `AttemptFailed(str(error)[:300])`; ok true -> return
     `{"ok": True, "branch": None, "note": f"draft {cls}/{draft}"}`. Write stdout and stderr
     to `log`.
4. `Queue.finish` needs no change (state `review` means the Owner reads the draft).

## Tests (`tests/aiplatform/test_local_queue_draft_jobs.py`, about 8)
Load `task_queue` as `tests/aiplatform/test_local_queue_scheduling.py` does. Monkeypatch
`tq.shim.worker_up`, `tq.shim.start_shim` (return a fake proc with `terminate()` recording
calls, a key, a port) and `tq.subprocess.run` (return a `subprocess.CompletedProcess`).
1. A `job: draft` task never runs `git` or `run.py` (the fake run records the command: it is
   the `aiplatform.jobs` one, with `--spec` and `--model-url`), and the key is in `env`, never
   in the command.
2. Success gives `ok`, `branch` None and the note `draft internal/drafts/x.md`.
3. `data_class: restricted` fails final without starting the shim.
4. Worker down fails with `infra` True.
5. Job answer `ok: false` fails with its error; no JSON fails "job gave no result"; timeout
   fails "job timed out".
6. The shim is terminated in every case above where it started.
7. A `job: code` task still goes the old way (monkeypatch `run_agent` to record it was called).
