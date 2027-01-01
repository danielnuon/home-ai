"""Tests for the replay set in trial_items."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_items
import trial_items
import work_items

COUNTS = {"first": 10, "spare": 2, "revert": 2}


@pytest.fixture
def queue(tmp_path: Path) -> Path:
    """An empty queue folder."""
    (tmp_path / "tasks").mkdir()
    return tmp_path


def _load(name: str, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The set as it was before the trial: once merged, its test files are no longer new."""

    def _before(checked: Any) -> Any:
        def look(one: Any, patterns: Any, exists: Any) -> Any:
            own = {s["file"] for s in one["slices"]}
            return checked(one, patterns, lambda p: p not in own and exists(p))

        return look

    monkeypatch.setattr(trial_items, "_checked", _before(trial_items._checked))
    return trial_items.load(trial_items.TOP, name, lambda _item: False)


def test_replay_load_returns_10_items(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Load replay returns 10 items with exactly id, requirements, base."""
    items = trial_items.load(trial_items.TOP, "replay", lambda _i: False)
    assert len(items) == 10
    for one in items:
        assert set(one.keys()) == {"id", "requirements", "base"}


def test_replay_load_filters_existing(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without replay-bills: 9 items, with it: 10."""
    items = trial_items.load(trial_items.TOP, "replay", lambda _i: False)
    assert len(items) == 10
    items2 = trial_items.load(trial_items.TOP, "replay", lambda i: i == "replay-bills")
    assert len(items2) == 9


def test_replay_start_creates_approved_folders_no_plan(
    queue: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Start writes 10 folders, each approved, no plan.json, replay.json has base."""
    items = trial_items.load(trial_items.TOP, "replay", lambda _i: False)
    written = trial_items.start(queue, items)
    assert len(written) == 10
    for one in items:
        folder = queue / work_items.FOLDER / one["id"]
        assert folder.is_dir()
        assert (folder / work_items.APPROVED).is_file()
        assert not (folder / "plan.json").exists()
        replay_file = folder / replay_items.FILE
        assert replay_file.is_file()
        data = json.loads(replay_file.read_text(encoding="utf-8"))
        assert data["version"] == 1
        assert data["base"] == one["base"]
        assert replay_items.start_ref(queue, {"work_item": one["id"]}) == one["base"]


def test_replay_start_adds_planner_tasks(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """After start, advance adds three -plan tasks and no -req."""
    items = trial_items.load(trial_items.TOP, "replay", lambda _i: False)
    trial_items.start(queue, items)
    added = []

    def add(_folder: str, task_id: str, _spec: str) -> None:
        added.append(task_id)

    work_items.advance(queue, {}, True, "now", add)
    plan_tasks = [t for t in added if t.endswith("-plan")]
    req_tasks = [t for t in added if t.endswith("-req")]
    assert len(plan_tasks) == 3
    assert len(req_tasks) == 0


def test_replay_main_no_returns_1(queue: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Asking no returns 1 and makes no item."""
    result = trial_items.main(["--queue", str(queue), "--set", "replay"], lambda _q: "no")
    assert result == 1
    work = queue / work_items.FOLDER
    assert not work.exists()


def test_replay_main_yes_returns_0(queue: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Asking yes returns 0."""
    result = trial_items.main(["--queue", str(queue), "--set", "replay"], lambda _q: "yes")
    assert result == 0


def test_replay_main_second_yes_returns_1(queue: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A second yes returns 1 because items were already started."""
    trial_items.main(["--queue", str(queue), "--set", "replay"], lambda _q: "yes")
    result = trial_items.main(["--queue", str(queue), "--set", "replay"], lambda _q: "yes")
    assert result == 1


def test_revert_still_gets_plan_no_replay(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A revert item gets plan.json and no replay.json."""
    items = _load("revert", monkeypatch)
    trial_items.start(queue, items)
    for one in items:
        folder = queue / work_items.FOLDER / one["id"]
        assert folder.is_dir()
        assert (folder / "plan.json").exists()
        assert not (folder / replay_items.FILE).exists()
