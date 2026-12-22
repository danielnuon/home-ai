"""Queue.path_exists fetches main once before calling a path missing (stale clone refusals)."""

import importlib.util
import subprocess
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue_refresh", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


class FakeGit:
    """Answers cat-file probes from a set of paths that a fetch can grow."""

    def __init__(self, before: set[str], after: set[str], fetch_rc: int = 0) -> None:
        """Paths on main before and after a fetch."""
        self.paths, self.after, self.fetch_rc = before, after, fetch_rc
        self.fetches = 0

    def __call__(self, cmd: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
        """Fake ``subprocess.run`` for the two git commands path_exists uses."""
        if "fetch" in cmd:
            self.fetches += 1
            if self.fetch_rc == 0:
                self.paths = self.after
            return subprocess.CompletedProcess(cmd, self.fetch_rc)
        path = cmd[-1].split(":", 1)[1]
        return subprocess.CompletedProcess(cmd, 0 if path in self.paths else 1)


@pytest.fixture
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """A queue whose clone exists (a .git folder) so path_exists asks git."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setattr(tq, "REPO", repo)
    return tq.Queue(tmp_path / "queue")


def test_present_path_needs_no_fetch(queue: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A path already on main answers True without fetching."""
    git = FakeGit({"a.py"}, {"a.py"})
    monkeypatch.setattr(tq.subprocess, "run", git)
    assert queue.path_exists("a.py") is True
    assert git.fetches == 0


def test_missing_path_found_after_fetch(queue: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file merged since the last fetch is found after one fetch."""
    git = FakeGit(set(), {"new.py"})
    monkeypatch.setattr(tq.subprocess, "run", git)
    assert queue.path_exists("new.py") is True
    assert git.fetches == 1


def test_really_missing_path_is_false(queue: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A path missing after the fetch is missing; a second miss soon after doesn't fetch again."""
    git = FakeGit(set(), set())
    monkeypatch.setattr(tq.subprocess, "run", git)
    assert queue.path_exists("nope.py") is False
    assert queue.path_exists("nope2.py") is False
    assert git.fetches == 1


def test_fetch_again_after_gap(queue: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Once FETCH_GAP_S has passed, the next miss fetches again."""
    git = FakeGit(set(), set())
    monkeypatch.setattr(tq.subprocess, "run", git)
    clock = iter([1000.0, 1000.0 + tq.FETCH_GAP_S + 1])
    monkeypatch.setattr(tq.time, "monotonic", lambda: next(clock))
    queue.path_exists("x.py")
    queue.path_exists("y.py")
    assert git.fetches == 2


def test_failed_fetch_never_blocks(queue: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the fetch fails, the path counts as present (can't tell)."""
    git = FakeGit(set(), set(), fetch_rc=1)
    monkeypatch.setattr(tq.subprocess, "run", git)
    assert queue.path_exists("x.py") is True
