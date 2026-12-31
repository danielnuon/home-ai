"""Tests for what the queue's review window looks at."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_window
import seeded_review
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
    task = tq.new_task("a", {"data_class": "public"}, None)
    window.q.save(task, "queued")
    assert window._waiting() is False
    window.q.save(task | {"state": "review", "branch": "local/a", "sha": "a" * 40}, "review")
    assert window._waiting() is True


def test_merged_work_with_a_frontier_verdict_waits(tmp_path: Path) -> None:
    """The frontier file is read: a merged branch in it can be compared."""
    window = _window(tmp_path)
    task = tq.new_task("a", {"data_class": "public"}, None) | {"branch": "local/a", "sha": "a" * 40}
    window.q.save(task | {"state": "done"}, "done")
    assert window._waiting() is False
    line = '{"id": "a", "verdict": "fix"}\n'
    (window.q.root / tq.local_review.FRONTIER_FILE).write_text(line)
    assert window._waiting() is True


def test_the_time_is_the_macs_wall_clock(tmp_path: Path) -> None:
    """Local time without a zone, which the settings use."""
    assert _window(tmp_path)._now().tzinfo is None


@pytest.fixture(autouse=True)
def _monkeypatch_load_seeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return no seeds so the seeded_review catalog is empty by default."""
    monkeypatch.setattr(seeded_review, "load_seeds", lambda root: [])


def test_seeds_fill_empty_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A window on an empty queue returns True when seeded reviews are available."""
    monkeypatch.setattr(
        seeded_review,
        "load_seeds",
        lambda root: [
            seeded_review.Seed(id="s1", path="a.py", hide=(), diff=""),
            seeded_review.Seed(id="s2", path="b.py", hide=(), diff=""),
            seeded_review.Seed(id="s3", path="c.py", hide=(), diff=""),
        ],
    )
    window = _window(tmp_path)
    assert window._waiting() is True
