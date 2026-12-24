---
id: rw6c-window-inputs
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw5-window-requests]
gates: [done:lr7-plan-reviews, done:rw3-window-request, done:rw4-window-phases]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - config/factory/review_window.json
  - tests/aiplatform/test_rw6c_window_inputs.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6c_window_inputs.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6c_window_inputs.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6c_window_inputs.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: what the review window looks at

## Goal
Add the reading parts of a class that will move the queue through the phases of scripts/local-coder/review_window.py. Nothing uses the class yet. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """import review_job
"""
new = """import review_job
import review_window
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        path = q.root / local_review.FRONTIER_FILE
        text = path.read_text(errors="replace") if path.is_file() else ""
        frontier, _problems = local_review.frontier_records(text)
        for task_id in local_review.candidates(q.tasks(), frontier):
"""
new = """        for task_id in local_review.candidates(q.tasks(), _frontier(q)):
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def plan_reviews(q: "Queue") -> None:
"""
new = '''def _frontier(q: "Queue") -> dict[str, dict[str, Any]]:
    """The frontier verdicts in the queue folder; a missing file counts as empty."""
    path = q.root / local_review.FRONTIER_FILE
    text = path.read_text(errors="replace") if path.is_file() else ""
    return local_review.frontier_records(text)[0]


class Window:
    """Moves the queue through the phases of the nightly review window (``review_window.py``)."""

    def __init__(self, q: "Queue") -> None:
        """Start with normal work."""
        self.q = q
        self.phase = "code"

    def _now(self) -> datetime.datetime:
        """The Mac's wall-clock time: the window's hours are local."""
        return datetime.datetime.now()

    def _settings(self) -> review_window.Settings:
        """The settings in the repo; a file that cannot be read means no window."""
        try:
            text = (HERE.parent.parent / review_window.SETTINGS_FILE).read_text()
        except (OSError, UnicodeDecodeError):
            text = ""
        return review_window.parse_settings(text)

    def _last_night(self) -> str:
        """The night of the last window tried, or nothing."""
        try:
            data = json.loads((self.q.root / review_window.STATE_FILE).read_text())
        except (OSError, ValueError):
            return ""
        found = data.get("night") if isinstance(data, dict) else None
        return found if isinstance(found, str) else ""

    def _waiting(self) -> bool:
        """Whether a review task, or a branch without one, waits for a review."""
        tasks = self.q.tasks()
        if any(t.get("job") == "review" and t["state"] == "pending" for t in tasks):
            return True
        return bool(local_review.candidates(tasks, _frontier(self.q)))


def plan_reviews(q: "Queue") -> None:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

Then create the settings file with this script:
```python
from pathlib import Path

line = '{"enabled": true, "start_hour": 1, "hours": 4}'
Path("config/factory/review_window.json").write_text(line + "\n")
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw6c_window_inputs.py with exactly this:
```python
# FILE tests/aiplatform/test_rw6c_window_inputs.py
"""Tests for what the queue's review window looks at."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window
import task_queue as tq


def _window(tmp_path: Path) -> Any:
    """A window over an empty queue."""
    return tq.Window(tq.Queue(tmp_path / "q"))


def test_the_repos_settings_are_valid(tmp_path: Path) -> None:
    """The window opens at one at night for four hours."""
    window = _window(tmp_path)
    assert window._settings() == review_window.Settings(enabled=True, start_hour=1, hours=4)
    assert window.phase == "code"


@pytest.mark.parametrize("data", [None, b"{", b"\xff\xfe"])
def test_settings_that_cannot_be_read_mean_no_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, data: bytes | None
) -> None:
    """A missing, broken or binary file turns the window off."""
    monkeypatch.setattr(tq, "HERE", tmp_path / "scripts" / "local-coder")
    path = tmp_path / review_window.SETTINGS_FILE
    path.parent.mkdir(parents=True)
    if data is not None:
        path.write_bytes(data)
    assert _window(tmp_path)._settings() == review_window.Settings()


@pytest.mark.parametrize(
    ("data", "night"),
    [
        (b'{"night": "2027-01-05"}\n', "2027-01-05"),
        (None, ""),
        (b"\xff", ""),
        (b"[]", ""),
        (b"{}", ""),
        (b'{"night": 5}', ""),
        (b"2027-01-05", ""),
    ],
)
def test_the_last_night(tmp_path: Path, data: bytes | None, night: str) -> None:
    """The night in the state file, or nothing when it cannot be read."""
    window = _window(tmp_path)
    if data is not None:
        (window.q.root / review_window.STATE_FILE).write_bytes(data)
    assert window._last_night() == night


def test_a_folder_in_the_files_place(tmp_path: Path) -> None:
    """Anything that is no file counts as no night."""
    window = _window(tmp_path)
    (window.q.root / review_window.STATE_FILE).mkdir()
    assert window._last_night() == ""


@pytest.mark.parametrize(("state", "waiting"), [("pending", True), ("running", False)])
def test_a_review_task_waits(tmp_path: Path, state: str, waiting: bool) -> None:
    """A review task that has not started yet is waiting; a running one is not."""
    window = _window(tmp_path)
    assert window._waiting() is False
    window.q.save(tq.new_task("rv-a", {"job": "review"}, None) | {"state": state}, state)
    assert window._waiting() is waiting


def test_only_a_finished_branch_waits(tmp_path: Path) -> None:
    """A code task counts once its branch can be reviewed."""
    window = _window(tmp_path)
    task = tq.new_task("a", {}, None)
    window.q.save(task, "queued")
    assert window._waiting() is False
    window.q.save(task | {"state": "review", "branch": "local/a", "sha": "a" * 40}, "review")
    assert window._waiting() is True


def test_merged_work_with_a_frontier_verdict_waits(tmp_path: Path) -> None:
    """The frontier file is read: a merged branch in it can be compared."""
    window = _window(tmp_path)
    task = tq.new_task("a", {}, None) | {"branch": "local/a", "sha": "a" * 40}
    window.q.save(task | {"state": "done"}, "done")
    assert window._waiting() is False
    line = '{"id": "a", "verdict": "fix"}\n'
    (window.q.root / tq.local_review.FRONTIER_FILE).write_text(line)
    assert window._waiting() is True


def test_the_time_is_the_macs_wall_clock(tmp_path: Path) -> None:
    """Local time without a zone, which the settings use."""
    assert _window(tmp_path)._now().tzinfo is None
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
