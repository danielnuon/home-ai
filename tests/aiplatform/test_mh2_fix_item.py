"""Tests for main_heal: the work item that repairs main, and what becomes of it."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import main_heal  # noqa: E402
import work_items  # noqa: E402
import work_plan  # noqa: E402

FIRST = "a1" * 20
ITEM = f"heal-{FIRST[:12]}"
SLICE = {
    "kind": "tests",
    "title": "Repair the test",
    "file": "tests/aiplatform/test_made_up.py",
    "test_file": "",
    "interface": "",
    "steps": ["Repair it."],
    "cases": ["one", "two", "three"],
    "read": [],
}


def decided(folder: Path) -> tuple[str, str]:
    """What the queue would do with the item next."""
    return work_plan.decide(work_items.facts(folder, {}, True))


def contents(folder: Path) -> dict[str, bytes]:
    """Every file of a folder with its bytes."""
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def status(queue: Path, *rows: tuple[str, str]) -> None:
    """Write status.json with these task ids and states."""
    tasks = [{"id": task_id, "state": state} for task_id, state in rows]
    (queue / "status.json").write_text(json.dumps({"tasks": tasks}))


@pytest.fixture
def item(tmp_path: Path) -> Path:
    """The folder of a fresh item."""
    assert main_heal.fix_item(tmp_path, FIRST, ["test", "lint"])
    return tmp_path / "work" / ITEM


def test_the_item_is_approved_and_asks_for_a_plan(item: Path) -> None:
    """The Owner is not asked: the item goes straight to its plan."""
    assert work_items.approved(item)
    assert decided(item)[0] == "ask_plan"
    assert [p.name for p in item.parent.iterdir()] == [ITEM]


def test_the_text_names_the_jobs_and_their_commands(item: Path) -> None:
    """Lint comes first, as in CI_JOBS, and the request says the same as the requirements."""
    shown = (item / work_items.SHOWN).read_text()
    assert shown == (item / work_items.REQUEST).read_text()
    assert shown == (
        "# Get main's checks green again\n\n"
        "## Problem\n"
        f"- CI's lint job fails on main since commit {FIRST[:12]}.\n"
        f"- CI's test job fails on main since commit {FIRST[:12]}.\n\n"
        "## Done when\n"
        f"1. Given main as it is now, when {work_plan.CI_JOBS['lint']} runs, then it passes\n"
        f"2. Given main as it is now, when {work_plan.CI_JOBS['test']} runs, then it passes\n\n"
        "## Leaves out\n"
        "- Skipping, loosening or removing a test or a check\n"
        "- Any change the failure doesn't need\n"
    )


def test_the_requirements_pass_the_real_parser(item: Path) -> None:
    """What is stored is what the planner's answer would have to look like."""
    text = (item / work_items.REQUIREMENTS).read_text()
    assert work_plan.parse_requirements(text, lambda _: True) == json.loads(text)


def test_a_second_call_changes_nothing(item: Path) -> None:
    """An interrupted pass can go on with the item that is there."""
    before = contents(item)
    assert main_heal.fix_item(item.parents[1], FIRST, ["test"])
    assert contents(item) == before


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        (work_items.CANCELLED, '{"version": 1}', False),
        (work_items.STATE, '{"state": "merged"}', False),
        (work_items.STATE, '{"state": "parked"}', False),
        (work_items.STATE, '{"state": "cancelled"}', False),
        (work_items.STATE, '{"state": "building"}', True),
        (work_items.STATE, "[]", True),
        (work_items.STATE, "{", True),
    ],
)
def test_an_item_that_ended_is_not_used_again(
    item: Path, name: str, text: str, expected: bool
) -> None:
    """Cancelled, merged and parked items never move again."""
    (item / name).write_text(text)
    assert main_heal.fix_item(item.parents[1], FIRST, ["test"]) is expected


def test_a_file_or_a_link_of_that_name_is_refused(tmp_path: Path) -> None:
    """Only a real folder counts as the item."""
    work = tmp_path / "work"
    work.mkdir()
    (work / ITEM).symlink_to(tmp_path / "nowhere")
    assert not main_heal.fix_item(tmp_path, FIRST, ["test"])
    (work / ITEM).unlink()
    (work / ITEM).write_text("")
    assert not main_heal.fix_item(tmp_path, FIRST, ["test"])


def test_a_linked_work_folder_is_refused(tmp_path: Path) -> None:
    """Nothing is written through a symbolic link."""
    other = tmp_path / "other"
    other.mkdir()
    (tmp_path / "work").symlink_to(other)
    assert not main_heal.fix_item(tmp_path, FIRST, ["test"])
    assert list(other.iterdir()) == []


def test_a_failed_write_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The error comes out and no half item stays."""

    def full(*_args: object) -> None:
        """Fail as a full disk does."""
        raise OSError("disk full")

    monkeypatch.setattr(work_items, "store_answer", full)
    with pytest.raises(OSError, match="disk full"):
        main_heal.fix_item(tmp_path, FIRST, ["test"])
    assert list((tmp_path / "work").iterdir()) == []


@pytest.mark.parametrize(
    ("first", "jobs"),
    [
        (FIRST[:39], ["test"]),
        (FIRST.upper(), ["test"]),
        (FIRST + "\n", ["test"]),
        (FIRST, []),
        (FIRST, ["motion"]),
        (FIRST, ["test", "motion"]),
    ],
)
def test_other_input_is_refused(tmp_path: Path, first: str, jobs: list[str]) -> None:
    """A wrong commit id or job raises before anything is written."""
    with pytest.raises(ValueError):
        main_heal.fix_item(tmp_path, first, jobs)
    assert list(tmp_path.iterdir()) == []


def test_a_merged_fix_is_left_alone(item: Path) -> None:
    """The last task of the chain is done: the fix reached main."""
    work_items.store_answer(item, "plan", {"version": 1, "slices": [SLICE]})
    status(item.parents[1], (f"{ITEM}-1", "done"), (f"{ITEM}-note", "done"))
    before = contents(item)
    assert main_heal.drop_item(item.parents[1], FIRST)
    assert contents(item) == before


@pytest.mark.parametrize(
    "rows",
    [
        [(f"{ITEM}-plan", "done"), (f"{ITEM}-1", "review"), (f"{ITEM}-note", "review")],
        [(f"{ITEM}-1", "done"), (f"{ITEM}-note", "review")],
        [("other-note", "done")],
        [],
    ],
)
def test_an_unmerged_fix_is_cancelled(item: Path, rows: list[tuple[str, str]]) -> None:
    """Planning done, or another item's task, does not mean the fix was merged."""
    work_items.store_answer(item, "plan", {"version": 1, "slices": [SLICE]})
    status(item.parents[1], *rows)
    assert not main_heal.drop_item(item.parents[1], FIRST)
    assert json.loads((item / work_items.CANCELLED).read_text()) == {"version": 1}
    assert decided(item) == ("none", "cancelled")


@pytest.mark.parametrize("text", [None, "{", "[]", '{"tasks": {}}', '{"tasks": [1, {"id": 2}]}'])
def test_no_plan_and_no_status_count_as_not_merged(item: Path, text: Any) -> None:
    """A status file that is missing or broken never counts as merged."""
    if text is not None:
        (item.parents[1] / "status.json").write_text(text)
    assert not main_heal.drop_item(item.parents[1], FIRST)
    assert decided(item) == ("none", "cancelled")


def test_no_item_makes_no_folder(tmp_path: Path) -> None:
    """Without an item there is nothing to stop."""
    assert not main_heal.drop_item(tmp_path, FIRST)
    assert list(tmp_path.iterdir()) == []


def test_a_link_to_a_real_folder_is_no_item(tmp_path: Path) -> None:
    """Neither call writes behind it."""
    other = tmp_path / "other"
    other.mkdir()
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / ITEM).symlink_to(other)
    assert not main_heal.fix_item(tmp_path, FIRST, ["test"])
    assert not main_heal.drop_item(tmp_path, FIRST)
    assert list(other.iterdir()) == []
