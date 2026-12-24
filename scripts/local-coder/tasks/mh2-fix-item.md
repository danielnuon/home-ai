---
id: mh2-fix-item
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [mh1-next-step]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh2_fix_item.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh2_fix_item.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh2_fix_item.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh2_fix_item.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: the work item that fixes it

## Goal
Write the bodies of `fix_item` and `drop_item` in scripts/local-coder/main_heal.py, exactly as their docstrings say. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/main_heal.py")
text = path.read_text()
old = """import dataclasses
from collections.abc"""
new = """import dataclasses
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections.abc"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    \"\"\"  # noqa: DOC502 the queue task writing the body raises it
    _ = queue, first, jobs
    _not_written("mh2-fix-item")
"""
new = """    \"\"\"  # noqa: DOC503 the bare raise passes on what the writes raised
    import work_items
    import work_plan

    if not re.fullmatch(r"[0-9a-f]{40}", first):
        raise ValueError("first must be a full commit id")
    if not jobs or not set(jobs) <= set(work_plan.CI_JOBS):
        raise ValueError("jobs must be some that the factory can repeat")
    work = queue / "work"
    if work.is_symlink():
        return False
    folder = _item_folder(queue, first)
    if os.path.lexists(folder):
        return _can_go_on(folder)
    work.mkdir(parents=True, exist_ok=True)
    wanted = _requirements(first, [job for job in work_plan.CI_JOBS if job in jobs])
    made = Path(tempfile.mkdtemp(prefix=".heal-", dir=work))
    try:
        work_items.write_file(made / work_items.REQUEST, work_plan.requirements_text(wanted))
        work_items.store_answer(made, "requirements", wanted)
        digest = hashlib.sha256((made / work_items.SHOWN).read_bytes()).hexdigest()
        approval = json.dumps({"version": 1, "digest": digest}) + "\\n"
        work_items.write_file(made / work_items.APPROVED, approval)
        made.rename(folder)
    except BaseException:
        shutil.rmtree(made, ignore_errors=True)
        raise
    return True


def _item_folder(queue: Path, first: str) -> Path:
    \"\"\"The folder of the work item for the red stretch that began at ``first``.\"\"\"
    return queue / "work" / f"heal-{first[:12]}"


def _can_go_on(folder: Path) -> bool:
    \"\"\"Whether what has the item's name is a real folder of an item that has not ended.\"\"\"
    import work_items

    if folder.is_symlink() or not folder.is_dir():
        return False
    if os.path.lexists(folder / work_items.CANCELLED):
        return False
    try:
        found = json.loads(work_items.read_file(folder / work_items.STATE) or "null")
    except (ValueError, RecursionError):
        found = None
    state = found.get("state") if isinstance(found, dict) else None
    return state not in ("merged", "parked", "cancelled")


def _requirements(first: str, jobs: Sequence[str]) -> dict[str, Any]:
    \"\"\"What the work item must reach: every one of ``jobs`` passes again.\"\"\"
    import work_plan

    since = first[:12]
    return {
        "version": 1,
        "title": "Get main's checks green again",
        "problem": [f"CI's {job} job fails on main since commit {since}." for job in jobs],
        "criteria": [
            {
                "given": "main as it is now",
                "when": f"{work_plan.CI_JOBS[job]} runs",
                "then": "it passes",
            }
            for job in jobs
        ],
        "leaves_out": [
            "Skipping, loosening or removing a test or a check",
            "Any change the failure doesn't need",
        ],
    }
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = queue, first
    _not_written("mh2-fix-item")
"""
new = """    import work_items

    folder = _item_folder(queue, first)
    if folder.is_symlink() or not folder.is_dir():
        return False
    by_id = _task_records(queue)
    ids = work_items.chain(folder, by_id)
    if ids and by_id.get(ids[-1], {}).get("state") == "done":
        return True
    work_items.write_file(folder / work_items.CANCELLED, json.dumps({"version": 1}) + "\\n")
    return False


def _task_records(queue: Path) -> dict[str, dict[str, Any]]:
    \"\"\"The queue's tasks by id; empty when the status file is missing or unreadable.\"\"\"
    try:
        found = json.loads((queue / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    tasks = found.get("tasks") if isinstance(found, dict) else None
    if not isinstance(tasks, list):
        return {}
    return {t["id"]: t for t in tasks if isinstance(t, dict) and isinstance(t.get("id"), str)}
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
Create tests/aiplatform/test_mh2_fix_item.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh2_fix_item.py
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
```

## Read only these
- `sed -n '/^def fix_item(/,/^def read_case(/p' scripts/local-coder/main_heal.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
