"""The replay command: reads a queue folder and prints the result."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import planner_cases
import replay_report
import trial_items
import work_items

CASES = planner_cases.load(trial_items.TOP)
NO_QUEUE = "That is not the queue's folder.\n"


def run(queue: Path, status: Any, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    """Write the queue's status and run the command on it. The exit code and the text."""
    raw = status if isinstance(status, bytes) else json.dumps(status).encode()
    (queue / "status.json").write_bytes(raw)
    code = replay_report.main(["--queue", str(queue)])
    return code, capsys.readouterr().out


def planned(queue: Path, **record: Any) -> list[dict[str, Any]]:
    """Give every replay a plan of one slice, and its task's record."""
    (queue / "tasks").mkdir()
    trial_items.start(queue, trial_items.load(trial_items.TOP, "replay", lambda _item: False))
    # Any plan that the rules accept will do: the first trial item's.
    sets = json.loads((trial_items.TOP / trial_items.ITEMS).read_text(encoding="utf-8"))["sets"]
    plan = {"version": 1, "slices": sets["first"][0]["slices"]}
    tasks = []
    for case in CASES:
        folder = queue / work_items.FOLDER / case["id"]
        work_items.store_answer(folder, "plan", plan)
        ids = work_items.chain(folder, {})
        assert ids
        tasks += [{"id": one, "attempts": 1, "history": []} | record for one in ids]
    return tasks


@pytest.mark.parametrize(
    "status",
    [b"{", b"\xff", [], {}, {"tasks": {}}, {"tasks": [{"name": "x"}]}, {"tasks": ["x"]}],
    ids=str,
)
def test_a_folder_that_is_no_queue_is_refused(
    tmp_path: Path, status: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every damaged status gets the same words."""
    assert run(tmp_path, status, capsys) == (1, NO_QUEUE)


def test_a_folder_without_a_status_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Also a path that is no folder."""
    (tmp_path / "file").write_text("x")
    for path in (tmp_path, tmp_path / "file"):
        assert replay_report.main(["--queue", str(path)]) == 1
        assert capsys.readouterr().out == NO_QUEUE


def test_nothing_has_ended_before_the_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A queue without replays is not a failed result."""
    told = (2, "Not finished: 0 of 10 items have ended.\n")
    assert run(tmp_path, {"tasks": []}, capsys) == told


def test_a_planner_that_gave_up_counts_as_no_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The planner tasks' records decide, so they must be read."""
    tasks = [{"id": f"{case['id']}-plan", "state": "blocked"} for case in CASES]
    code, text = run(tmp_path, {"tasks": tasks}, capsys)
    assert code == 1
    assert "Valid plans: 0 of 10." in text
    code, text = run(tmp_path, {"tasks": tasks[1:]}, capsys)
    assert (code, text) == (2, "Not finished: 9 of 10 items have ended.\n")


def test_tasks_that_passed_at_once_pass_the_replay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Read from real item folders, and nothing in the queue changes."""
    tasks = planned(tmp_path, state="review")
    (tmp_path / "status.json").touch()
    before = {path for path in tmp_path.rglob("*")}
    code, text = run(tmp_path, {"tasks": tasks}, capsys)
    assert code == 0
    assert text.startswith("Passed.\nValid plans: 10 of 10.\n")
    assert f"Tasks that passed at the first try: {len(tasks)} of {len(tasks)}." in text
    assert {path for path in tmp_path.rglob("*")} == before


def test_tasks_that_needed_a_second_try_do_not(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The plans are valid, but the bar is about first tries."""
    tasks = planned(tmp_path, state="done", attempts=2)
    code, text = run(tmp_path, {"tasks": tasks}, capsys)
    assert code == 1
    assert text.startswith("Not passed.\nValid plans: 10 of 10.\n")
    assert f"Tasks that passed at the first try: 0 of {len(tasks)}." in text
