"""The factory's first trial: its items pass the planner's checks and enter the queue approved."""

import io
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import spec_check
import trial_items
import work_items
import work_plan

COUNTS = {"first": 10, "spare": 2, "revert": 2}


@pytest.fixture
def queue(tmp_path: Path) -> Path:
    """An empty queue folder."""
    (tmp_path / "tasks").mkdir()
    return tmp_path


def _load(name: str, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The set as it was before the trial: once merged, its test files are no longer new."""
    monkeypatch.setattr(trial_items, "_checked", _before(trial_items._checked))
    return trial_items.load(trial_items.TOP, name, lambda _item: False)


def _before(checked: Any) -> Any:
    """``_checked`` for a checkout that doesn't have the item's own files yet."""

    def look(one: Any, patterns: Any, exists: Any) -> Any:
        own = {s["file"] for s in one["slices"]}
        return checked(one, patterns, lambda p: p not in own and exists(p))

    return look


@pytest.mark.parametrize("name", COUNTS)
def test_every_item_is_low_risk_and_builds_specs_the_queue_takes(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each item becomes R0 tasks only, and every spec passes the check at arrival."""
    items = _load(name, monkeypatch)
    assert len({one["id"] for one in items}) == len(items) == COUNTS[name]
    for one in items:
        text = work_plan.requirements_text(one["requirements"])
        for task_id, spec in work_plan.slice_specs(one["id"], text, one["slices"]):
            assert "\nrisk: R0\n" in spec, task_id
            assert spec_check.problems(spec, lambda _path: True) == []


def test_started_items_are_approved_and_queue_their_tasks(
    queue: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The queue goes straight to building: no planner task, three items at a time."""
    ids = trial_items.start(queue, _load("first", monkeypatch))
    assert len(ids) == COUNTS["first"]
    assert all(work_items.approved(queue / "work" / i) for i in ids)
    added: list[str] = []
    work_items.advance(queue, {}, True, "now", lambda _item, task, _spec: added.append(task))
    assert added == [f"trial-0{n}{end}" for n in (1, 2, 3) for end in ("-1", "-note")]
    assert not [p for p in (queue / "work").iterdir() if p.name.startswith(".")]


def test_an_item_that_is_there_is_left_alone(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Starting twice adds nothing, and a cancelled item stays cancelled."""
    items = _load("revert", monkeypatch)
    trial_items.start(queue, items)
    (queue / "work" / "revert-1" / work_items.CANCELLED).write_text("{}")
    assert trial_items.start(queue, items) == []
    assert (queue / "work" / "revert-1" / work_items.CANCELLED).exists()


def test_a_failure_leaves_no_half_item(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A disk error part-way removes the draft."""
    items = _load("revert", monkeypatch)

    def full(*_args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(work_items, "store_answer", full)
    with pytest.raises(OSError, match="disk full"):
        trial_items.start(queue, items)
    assert list((queue / "work").iterdir()) == []


@pytest.mark.parametrize(("answer", "code"), [("", 1), ("y", 1), ("no", 1), ("YES ", 0)])
def test_only_a_yes_starts_the_trial(
    queue: Path, monkeypatch: pytest.MonkeyPatch, answer: str, code: int
) -> None:
    """The Owner reads every text first; anything but yes starts nothing."""
    items = _load("revert", monkeypatch)
    monkeypatch.setattr(trial_items, "load", lambda *_args: items)
    assert trial_items.main(["--queue", str(queue), "--set", "revert"], lambda _q: answer) == code
    assert (queue / "work" / "revert-1").exists() is (code == 0)


def test_a_merged_item_does_not_stop_the_rest(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An item that was started before isn't checked again: its test file is on main by then."""
    checked = trial_items._checked

    def merged(one: Any, patterns: Any, _exists: Any) -> Any:
        own = {s["file"] for s in one["slices"]}
        return checked(one, patterns, lambda path: path in own or "/test_" not in path)

    monkeypatch.setattr(trial_items, "_checked", merged)
    arguments = ["--queue", str(queue), "--set", "spare"]
    with pytest.raises(ValueError, match="must be new"):
        trial_items.main(arguments, lambda _q: "yes")
    (queue / "work" / "trial-11").mkdir(parents=True)
    (queue / "work" / "trial-12").symlink_to(queue / "gone")
    assert trial_items.main(arguments, lambda _q: "yes") == 1
    assert "started before" in capsys.readouterr().out


def test_a_pipe_cannot_answer(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without a terminal nothing is asked and nothing starts."""
    monkeypatch.setattr("sys.stdin", io.StringIO("yes\n"))
    assert trial_items.main(["--queue", str(queue)]) == 1
    assert "Run this in Terminal" in capsys.readouterr().out
    assert not (queue / "work").exists()


def test_another_folder_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A mistyped path gets no work folder."""
    assert trial_items.main(["--queue", str(tmp_path)], lambda _q: "yes") == 1
    assert "not the queue" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_a_code_slice_is_refused() -> None:
    """Behaviour changes don't belong in the first trial."""
    stub = 'def f() -> int:\n    """One."""\n    raise NotImplementedError'
    one = {
        "id": "x",
        "requirements": {},
        "slices": [
            {
                "kind": "code",
                "title": "t",
                "file": "src/aiplatform/jobs/new_thing.py",
                "test_file": "tests/aiplatform/test_new_thing.py",
                "interface": stub,
                "steps": ["s"],
                "cases": ["a", "b", "c"],
                "read": [],
            }
        ],
    }
    with pytest.raises(ValueError, match="changes no code"):
        trial_items._checked(one, [], lambda _path: False)
