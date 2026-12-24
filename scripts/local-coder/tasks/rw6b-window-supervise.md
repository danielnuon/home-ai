---
id: rw6b-window-supervise
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw6d-window-closed]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_rw6b_window_supervise.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw6b_window_supervise.py tests/aiplatform/test_rw6a_window_steps.py tests/aiplatform/test_lr7_plan_reviews.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_scheduling.py tests/aiplatform/test_queue_sampling_clock.py tests/aiplatform/test_su1b_drain_restart.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6b_window_supervise.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_rw6b_window_supervise.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: one drain for code updates and the review window

## Goal
Connect the class `Window` to `supervise`, so that restarting on new code and opening the nightly review window are one mechanism. Each phase starts only its own kind of task. Without a window the supervisor works as before. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/task_queue.py")
text = path.read_text()
old = """    planner: Callable[[Queue], None] | None = None,
) -> None:
"""
new = """    planner: Callable[[Queue], None] | None = None,
    window: "Window | None" = None,
) -> None:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            last_plan = _poll_reviews(q, planner, last_plan, draining)
            ready = q.eligible()
"""
new = """            phase, last_plan = _step(window, len(running), draining, last_plan)
            last_plan = _poll_reviews(
                q, planner, last_plan, draining if phase == "restart" else None
            )
            ready = _startable(q.eligible(), window, phase)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """                []
                if draining
                else choose("""
new = """                []
                if phase == "restart"
                else choose("""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            if not running:
                _finish(q, draining)
"""
new = """            if not running and phase in ("code", "restart"):
                _finish(q, draining)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def _poll_reviews(
"""
new = '''def _step(
    window: "Window | None", running: int, draining: str | None, last_plan: float | None
) -> tuple[str, float | None]:
    """The phase of this pass, and None as the last planning time when reviews begin."""
    if window is None:
        return ("restart" if draining else "code"), last_plan
    before = window.phase
    phase = window.step(running, draining is not None)
    begins = phase == "review" and before != "review"
    return phase, None if begins else last_plan


def _startable(ready: list[Task], window: "Window | None", phase: str) -> list[Task]:
    """The tasks this phase may start; without a window, all of them."""
    if window is None:
        return ready
    return [t for t in ready if review_window.may_start(phase, t.get("job"))]


def _poll_reviews(
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        planner=plan_reviews,
    )
"""
new = """        planner=plan_reviews,
        window=Window(q),
    )
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw6b_window_supervise.py with exactly this:
```python
# FILE tests/aiplatform/test_rw6b_window_supervise.py
"""Tests that code updates and the review window share one drain."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


class Script:
    """A window that goes through these phases, the last one for ever."""

    def __init__(self, *phases: str) -> None:
        """Start before the first phase."""
        self.phases = list(phases)
        self.phase = "code"
        self.seen: list[tuple[int, bool]] = []

    def step(self, running: int, update: bool) -> str:
        """The next phase."""
        self.seen.append((running, update))
        self.phase = self.phases.pop(0) if len(self.phases) > 1 else self.phases[0]
        return self.phase


def _queue(tmp_path: Path, *jobs: str) -> Any:
    """A queue with one ready task for each kind of job, named after it."""
    q = tq.Queue(tmp_path / "q")
    for job in jobs:
        q.save(tq.new_task(job, {"job": job}, None), "queued")
    return q


def _supervise(q: Any, script: Script | None, **more: Any) -> list[str]:
    """Run the supervisor; returns the tasks that ran, in order."""
    ran: list[str] = []

    def runner(task: Any, _base: str, _q: Any) -> dict[str, Any]:
        ran.append(task["id"])
        return {"ok": True, "branch": None, "note": "made-up"}

    tq.supervise(q, 1, runner, 0.05, window=script, **more)
    return ran


def _restarts(q: Any) -> bool:
    """Whether the queue asked to be started again."""
    return bool((q.root / "control" / "supervisor.restart").exists())


def test_each_phase_starts_only_its_own_kind(tmp_path: Path) -> None:
    """Code runs in the phase code, reviews in review, and nothing in between."""
    q = _queue(tmp_path, "code", "review")
    script = Script("closing", "closing", "review", "review", "leaving", "leaving", "code")
    assert _supervise(q, script) == ["review", "code"]
    assert not _restarts(q)


@pytest.mark.parametrize("phase", ["closing", "opening", "leaving"])
def test_nothing_starts_between_the_two(tmp_path: Path, phase: str) -> None:
    """The tasks are still waiting when the queue restarts."""
    q = _queue(tmp_path, "code", "review")
    assert _supervise(q, Script(phase, phase, "restart")) == []
    assert {t["state"] for t in q.tasks()} == {"pending"}


def test_the_supervisor_stays_until_the_window_is_over(tmp_path: Path) -> None:
    """With nothing to do it still polls in every phase but code."""
    script = Script("closing", "opening", "review", "leaving", "code")
    assert _supervise(_queue(tmp_path), script) == []
    assert len(script.seen) == 5


def test_an_update_reaches_the_window_and_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The update stays known on every pass, and restart ends the queue as before."""
    monkeypatch.setattr(tq, "UPDATE_CHECK_S", 0)
    q = _queue(tmp_path, "code")
    script = Script("leaving", "leaving", "restart")
    assert _supervise(q, script, update_check=lambda: "c" * 40) == []
    assert script.seen == [(0, True)] * 3
    assert _restarts(q)


def test_a_running_task_is_collected_before_the_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The queue does not end while a task runs."""
    monkeypatch.setattr(tq, "UPDATE_CHECK_S", 0)
    q = _queue(tmp_path, "code")
    shas = iter([None])
    script = Script("code", "restart")
    assert _supervise(q, script, update_check=lambda: next(shas, "c" * 40)) == ["code"]
    assert q.load("code")["state"] == "review"
    assert _restarts(q)


def test_the_planner_runs_when_reviews_begin(tmp_path: Path) -> None:
    """It runs at once when the reviewer is loaded, not up to a minute later."""
    script = Script("closing", "review", "review", "leaving", "code")
    planned: list[str] = []
    _supervise(_queue(tmp_path), script, planner=lambda _q: planned.append(script.phase))
    assert planned == ["closing", "review"]


def test_the_planner_rests_before_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is added to a queue that is about to end."""
    monkeypatch.setattr(tq, "UPDATE_CHECK_S", 0)
    script = Script("restart")
    planned: list[str] = []
    more = {"planner": lambda _q: planned.append(script.phase), "update_check": lambda: "c" * 40}
    _supervise(_queue(tmp_path), script, **more)
    assert planned == []


def test_without_a_window_everything_runs(tmp_path: Path) -> None:
    """The older way of starting the supervisor holds nothing back."""
    assert sorted(_supervise(_queue(tmp_path, "code", "review"), None)) == ["code", "review"]


def test_main_uses_a_window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The installed queue has the nightly window."""
    given: list[Any] = []
    monkeypatch.setattr(sys, "argv", ["task_queue.py", "run", "--root", str(tmp_path / "q")])
    monkeypatch.setattr(tq, "EXPORT_DIR", tmp_path / "export")
    monkeypatch.setattr(tq, "supervise", lambda *_a, **kw: given.append(kw["window"]))
    tq.main()
    assert isinstance(given[0], tq.Window)
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' scripts/local-coder/task_queue.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
