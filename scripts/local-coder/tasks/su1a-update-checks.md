---
id: su1a-update-checks
kind: feature
risk: R2
priority: 2
steps: 90
minutes: 50
data_class: public
gates: [done:ty1-queue-types]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_su1a_update_checks.py
checks:
  - python -m pytest -q tests/aiplatform/test_su1a_update_checks.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_su1a_update_checks.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_su1a_update_checks.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: check for merged queue code (helpers only)

## Goal
First half of a split (the supervisor wiring follows in su1b). The supervisor runs from its own worktree, which its LaunchAgent moves to `origin/main` only at start, so merged queue fixes wait for a manual restart. Add the constants and three helpers below to scripts/local-coder/task_queue.py. Do not change `supervise` or `main`. This file is protected: an independent reviewer reads every line.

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

Create tests/aiplatform/test_su1a_update_checks.py. Import the module as tests/aiplatform/test_local_queue_scheduling.py does (read its first 60 lines to see how it builds a `Queue` in `tmp_path`). Never use the network or git: monkeypatch `subprocess.run` with a fake that returns canned results by command, and pass `fetch` fakes to `main_ci_green`. Tests:
- `queue_code_update`: diff exit 1 returns the sha; exit 0 returns None; a failed fetch returns None without running diff; the diff command contains every entry of `CODE_PATHS`.
- `main_ci_green`: completed success returns True; in progress, failure, an empty list, a second `ci` entry that failed, invalid JSON, a fetch that raises, and a 39-character sha (no fetch made) return False.

## Read only these
- `sed -n 54,100p scripts/local-coder/task_queue.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue_scheduling.py`
- `grep -n "^import\|^from" scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
