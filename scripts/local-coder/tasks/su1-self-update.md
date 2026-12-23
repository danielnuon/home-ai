---
id: su1-self-update
kind: feature
risk: R2
priority: 2
steps: 100
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_su1_self_update.py
checks:
  - python -m pytest -q tests/aiplatform/test_su1_self_update.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_su1_self_update.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_su1_self_update.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: pick up merged queue code without a manual restart

## Goal
The supervisor runs from its own worktree (`HERE.parent.parent`), which its LaunchAgent moves to `origin/main` only when it starts. The supervisor exits when idle, but a busy queue never goes idle, so merged queue fixes wait for the Owner to restart it by hand. Make a busy supervisor drain and exit by itself when its own code changed on main and main's CI is green; the LaunchAgent then starts it again on the new code. Change only scripts/local-coder/task_queue.py: add the constants and functions below, give `supervise` one new keyword argument, and pass the real checker from `main`. This file is protected: an independent reviewer reads every line.

Add after the existing constants:

```python
UPDATE_CHECK_S = 600
"""Seconds between checks for merged queue code."""
CI_CHECKS_URL = (
    "https://api.github.com/repos/danielnuon/home-ai/commits/{sha}/check-runs?check_name=ci"
)
"""GitHub's check runs named ``ci`` for one commit (public repository, no token). Wrap the string
with implicit concatenation to keep lines under 100 characters, here and in ``CODE_PATHS``."""
CODE_PATHS = [
    "scripts/local-coder/",
    ":(exclude)scripts/local-coder/tasks/",
    ":(exclude)scripts/local-coder/README.md",
]
"""What counts as the queue's own code; task specs and the README do not."""
```

1. `queue_code_update(worktree: Path) -> str | None`: run `git -C <worktree> fetch -q origin +refs/heads/main:refs/remotes/origin/main` (timeout 120; a failure returns None), then `git -C <worktree> rev-parse refs/remotes/origin/main` for `sha`, then `git -C <worktree> diff --quiet HEAD <sha> -- <CODE_PATHS...>`. Exit 1 means the code differs: return `sha`. Exit 0, or any other exit or error, returns None. Use `subprocess.run(..., capture_output=True, text=True, check=False, timeout=...)` throughout.
2. `main_ci_green(sha: str, fetch: Callable[[str], bytes] | None = None) -> bool`: `fetch(url)` returns the response body; the default opens the URL with `urllib.request.urlopen(url, timeout=20)` and a `User-Agent: home-ai-queue` header. True only when the JSON has a list `check_runs` with at least one entry whose `name == "ci"`, `status == "completed"` and `conclusion == "success"`, and no entry named `ci` with any other conclusion. Any exception or other shape returns False. `sha` must match `^[0-9a-f]{40}$`, else False without fetching.
3. `update_ready(worktree: Path) -> str | None`: `sha = queue_code_update(worktree)`; return `sha` when it is not None and `main_ci_green(sha)`, else None.
4. `supervise(q, workers, runner, idle_poll_s=10, *, update_check: Callable[[], str | None] = lambda: None)`: keep the current loop, and add:
   - Call `update_check()` at most every `UPDATE_CHECK_S` seconds (monotonic clock; the first call happens on the first loop pass after `UPDATE_CHECK_S` seconds, not at start), and only while not already draining.
   - When it returns a sha: set draining, and log `f"queue code changed on main ({sha[:12]}); finishing running tasks, then restarting"` with `q.log`.
   - While draining, claim no new task, but keep ingesting, applying controls and collecting finished tasks.
   - When draining and nothing is running: `q.write_status()`, log `"exiting to pick up new queue code"`, touch `q.root / "control" / "supervisor.restart"` (the LaunchAgent watches that folder, so it starts the supervisor again at once; the next supervisor deletes the unknown control file as it does today), and return.
   - Without an update, behaviour is unchanged: return when nothing is running or ready.
5. `main`: pass `update_check=lambda: update_ready(HERE.parent.parent)` to `supervise`.

Why this cannot loop: the restarted supervisor runs the code at `origin/main`, so `queue_code_update` returns None until the next merge. A new supervisor that fails to start is retried by the LaunchAgent only on its 15-minute interval or the next inbox or control file, never in a tight loop.

Create tests/aiplatform/test_su1_self_update.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (read its first 60 lines to see how it builds a `Queue` in `tmp_path` and runs `supervise` with a fake runner). Never use the network or git: monkeypatch `subprocess.run` with a fake that returns canned results by command, and pass `fetch` fakes to `main_ci_green`. Tests:
- `queue_code_update`: diff exit 1 returns the sha; exit 0 returns None; a failed fetch returns None without running diff; the diff command contains every entry of `CODE_PATHS`.
- `main_ci_green`: completed success returns True; in progress, failure, an empty list, a second `ci` entry that failed, invalid JSON, a fetch that raises, and a 39-character sha (no fetch made) return False.
- `supervise` with a fake clock (monkeypatch `time.monotonic` and `time.sleep`) and a runner whose first task is still running when the update arrives: no task is claimed after the update, the running one is collected, `control/supervisor.restart` exists afterwards, and the log has both messages.
- `update_check` is not called before `UPDATE_CHECK_S` has passed, and not called again while draining.
- With `update_check` returning None, `supervise` behaves as before: it runs ready tasks and returns when none is left, and writes no `supervisor.restart`.

## Read only these
- `sed -n 54,100p scripts/local-coder/task_queue.py`
- `sed -n '/^def supervise(/,/^if __name__/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def apply_controls(/,+30p' scripts/local-coder/task_queue.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue_scheduling.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
