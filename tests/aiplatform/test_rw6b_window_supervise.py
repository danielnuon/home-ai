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
