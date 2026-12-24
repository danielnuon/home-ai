---
id: rw6a-window-steps
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw6c-window-inputs]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rw6a_window_steps.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6a_window_steps.py tests/aiplatform/test_rw6c_window_inputs.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6a_window_steps.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6a_window_steps.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: the review window's steps

## Goal
Give the class `Window` its method `step`, which returns the new phase and asks the worker to swap models. Nothing uses the class yet: rw6b connects it to `supervise`. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    def _now(self) -> datetime.datetime:
"""
new = '''    def step(self, running: int, update: bool) -> str:
        """Move to the next phase and do what it needs; a fault is logged and changes nothing.

        Args:
            running: How many tasks are running.
            update: Whether merged queue code waits for a restart.

        Returns:
            The phase from now on.
        """
        before = self.phase
        try:
            self.phase = self._next(running, update)
        except Exception as err:  # noqa: BLE001 (the window must never stop the queue)
            self.q.log(f"review window: step from {before} failed: {err}")
        if self.phase != before:
            self.q.log(f"review window: {before} to {self.phase}")
        return self.phase

    def _next(self, running: int, update: bool) -> str:
        """The next phase; asks the worker to swap models on the way in and out."""
        now, settings = self._now(), self._settings()
        night = review_window.night(now, settings)

        def after(phase: str) -> str:
            found = shim.window_open([name for name, _repo in local_review.REVIEWERS])
            waiting = bool(night) and self._waiting()
            last = self._last_night()
            facts = review_window.Facts(now, update, running, found, waiting, last)
            return review_window.next_phase(phase, facts, settings)

        phase = after(self.phase)
        if phase == "opening":
            # Written first, so that a crash cannot try again all night.
            state = self.q.root / review_window.STATE_FILE
            state.write_text(json.dumps({"night": night}) + "\\n")
            shim.set_window(review_window.ask_minutes(now, settings))
            return after("opening")
        if phase == self.phase == "leaving" and not running:
            shim.set_window(0)
        return phase

    def _now(self) -> datetime.datetime:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw6a_window_steps.py with exactly this:
```python
# FILE tests/aiplatform/test_rw6a_window_steps.py
"""Tests for the steps of the queue's review window."""

import datetime
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window
import task_queue as tq

NIGHT = datetime.datetime(2027, 1, 5, 2, 0)


class Mac:
    """A made-up worker, clock and queue around one window."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """Two at night, a branch waits, and the worker agrees to everything."""
        self.patch = monkeypatch
        self.open = False
        self.agrees = True
        self.now = NIGHT
        self.waiting = True
        self.settings = review_window.Settings(enabled=True, start_hour=1, hours=4)
        self.asked: list[int] = []
        self.logged: list[str] = []
        self.q = tq.Queue(tmp_path / "q")
        monkeypatch.setattr(self.q, "log", self.logged.append)
        monkeypatch.setattr(tq.shim, "window_open", self._window_open)
        monkeypatch.setattr(tq.shim, "set_window", self._set_window)
        self.window = self.fresh()

    def _window_open(self, names: list[str]) -> bool:
        assert names == ["qwen3.6-27b"]
        return self.open

    def _set_window(self, minutes: int) -> bool:
        self.asked.append(minutes)
        if self.agrees:
            self.open = minutes > 0
        return self.agrees

    def fresh(self) -> Any:
        """A window as after a restart of the queue."""
        window = tq.Window(self.q)
        self.patch.setattr(window, "_now", lambda: self.now)
        self.patch.setattr(window, "_waiting", lambda: self.waiting)
        self.patch.setattr(window, "_settings", lambda: self.settings)
        return window

    def steps(self, *running: int, update: bool = False) -> list[str]:
        """The phases after one step for each number of running tasks."""
        return [self.window.step(n, update) for n in running]


@pytest.fixture
def mac(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mac:
    """The made-up Mac."""
    return Mac(monkeypatch, tmp_path)


def test_one_night(mac: Mac) -> None:
    """Coding ends, the reviewer loads, reviews run, and the coder comes back."""
    assert mac.steps(1, 1) == ["closing", "closing"]
    assert mac.asked == []
    assert mac.steps(0) == ["review"]
    assert mac.asked == [210]
    assert mac.window._last_night() == "2027-01-05"
    assert mac.steps(0, 1) == ["review", "review"]
    mac.waiting = False
    assert mac.steps(1, 0, 1) == ["review", "leaving", "leaving"]
    assert mac.asked == [210]
    assert mac.steps(0, 0) == ["leaving", "code"]
    assert mac.asked == [210, 0]
    mac.waiting = True
    assert mac.steps(0) == ["code"]
    assert len(mac.logged) == 4
    assert "closing" in mac.logged[0] and "review" in mac.logged[1]


def test_a_refused_window_is_tried_once_a_night(mac: Mac) -> None:
    """After a refusal the queue codes on, also after a restart, until the next night."""
    mac.agrees = False
    assert mac.steps(0, 0, 0) == ["closing", "code", "code"]
    mac.window = mac.fresh()
    assert mac.steps(0, 0) == ["code", "code"]
    mac.now += datetime.timedelta(days=1)
    mac.agrees = True
    assert mac.steps(0, 0) == ["closing", "review"]
    assert mac.asked == [210, 210]


def test_the_owner_takes_the_model_back(mac: Mac) -> None:
    """When the worker closes the window, coding goes on at once."""
    mac.steps(0, 0)
    mac.open = False
    assert mac.steps(1) == ["code"]
    assert mac.asked == [210]


def test_a_restart_during_a_window(mac: Mac) -> None:
    """A new queue process finds the reviewer loaded and goes on with reviews."""
    mac.open = True
    assert mac.steps(0) == ["review"]


def test_an_update_ends_the_window_first(mac: Mac) -> None:
    """The coder is loaded again before the queue restarts."""
    mac.steps(0, 0)
    phases = mac.steps(1, 0, 0, 0, update=True)
    assert phases == ["leaving", "leaving", "code", "restart"]
    assert (mac.open, mac.asked) == (False, [210, 0])


def test_the_way_back_is_asked_for_until_it_works(mac: Mac) -> None:
    """A worker that does not swap back is asked again, and nothing else starts."""
    mac.steps(0, 0)
    mac.waiting = False
    mac.agrees = False
    assert mac.steps(0, 0, 0) == ["leaving"] * 3
    mac.agrees = True
    assert mac.steps(0, 0) == ["leaving", "code"]
    assert mac.asked == [210, 0, 0, 0]


def test_no_window_by_day_or_when_off(mac: Mac) -> None:
    """Outside the hours, and with settings that are off, the queue only codes."""
    mac.now = datetime.datetime(2027, 1, 5, 12, 0)
    assert mac.steps(0, 0) == ["code", "code"]
    mac.now = NIGHT
    mac.settings = review_window.Settings()
    assert mac.steps(0, 0) == ["code", "code"]
    assert mac.asked == []


def test_a_fault_changes_nothing(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    """A step that fails is logged and leaves the phase."""

    def boom(_names: object) -> bool:
        raise RuntimeError("made-up fault")

    mac.steps(0)
    mac.logged.clear()
    monkeypatch.setattr(tq.shim, "window_open", boom)
    assert mac.steps(0) == ["closing"]
    assert len(mac.logged) == 1 and "made-up fault" in mac.logged[0]


def test_no_window_without_a_note_of_the_night(mac: Mac) -> None:
    """When the night cannot be written down, the worker is not asked."""
    (mac.q.root / review_window.STATE_FILE).mkdir()
    assert mac.steps(0, 0) == ["closing", "closing"]
    assert mac.asked == []
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
