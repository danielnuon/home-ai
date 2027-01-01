"""Starts the factory's first trial: finished, approved work items in one step (spec v2 9.3.6, F1).

Stage F1 tests the back end alone: build, review, merge and undo. So these items come with their
requirements and plan, and no planner runs. Each one only adds tests or a page. Running this and
answering ``yes`` is the Owner's approval of the texts it prints; nothing else may run it. It
writes only new folders in ``queue/work/`` and never changes an item that is there.

    python scripts/local-coder/trial_items.py --queue ~/home-ai/queue --set first
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import diffcheck
import planner_cases
import replay_items
import work_items
import work_plan

TOP = Path(__file__).resolve().parents[2]
"""The checkout the items are checked against."""
ITEMS = "config/factory/trial_items.json"
"""``{"version": 1, "sets": {"<name>": [{"id", "requirements", "slices"}, ...]}}``."""
PATTERNS = "config/factory/protected_paths.txt"


def load(top: Path, name: str, there: Callable[[str], bool]) -> list[dict[str, Any]]:
    """One set of trial items, checked as if a planner had written them.

    Args:
        top: A checkout of ``main``.
        name: The set.
        there: Whether an item was started before. Those are left out unchecked, because a test
            file that has been merged is no longer new.

    Returns:
        Per item its ``id``, ``requirements`` and ``slices``, as ``work_plan`` accepts them.
        For the ``replay`` set, each item has ``id``, ``requirements`` and ``base``, and no
        plan: it starts at an old commit and never merges.

    Raises:
        ValueError: No such set, an id that is not ``work_plan.ITEM_ID``, a text or plan that
            ``work_plan`` refuses, or a slice that changes code.
    """
    if name == "replay":
        return [
            {k: one[k] for k in ("id", "requirements", "base")}
            for one in planner_cases.load(top)
            if not there(one["id"])
        ]
    sets = work_plan.read_object((top / ITEMS).read_text(encoding="utf-8"), ("version", "sets"))
    if name not in sets["sets"]:
        raise ValueError("no such set")
    found = [one for one in sets["sets"][name] if not there(one["id"])]
    patterns = diffcheck.load_patterns((top / PATTERNS).read_text(encoding="utf-8"))
    return [_checked(one, patterns, lambda p: (top / p).exists()) for one in found]


def _checked(
    one: Mapping[str, Any], patterns: Sequence[str], exists: Callable[[str], bool]
) -> dict[str, Any]:
    """One item, its two texts read by the planner's own parsers."""
    if not re.fullmatch(work_plan.ITEM_ID, one["id"]):
        raise ValueError("bad item id")
    plan = json.dumps({"version": 1, "slices": one["slices"]})
    slices = work_plan.parse_plan(plan, patterns, exists)
    if any(s["kind"] == "code" for s in slices):
        raise ValueError(f"{one['id']}: a trial item changes no code")
    # The texts are in this public repository already, so there is nothing left to scrub.
    requirements = work_plan.parse_requirements(json.dumps(one["requirements"]), lambda _t: True)
    return {"id": one["id"], "requirements": requirements, "slices": slices}


def start(queue: Path, items: Sequence[Mapping[str, Any]]) -> list[str]:
    """Write each item as an approved work item, unless its folder is there already.

    A folder is filled beside the others under a name the queue ignores and then renamed, so the
    queue never sees half an item. Replays have no plan: they start at an old commit and never
    merge.

    Args:
        queue: The queue folder.
        items: From :func:`load`.

    Returns:
        The ids that were written.
    """
    base = queue / work_items.FOLDER
    base.mkdir(exist_ok=True)
    written = []
    for one in items:
        folder = base / one["id"]
        if os.path.lexists(folder):
            continue
        draft = Path(tempfile.mkdtemp(prefix=".trial-", dir=base))
        try:
            _fill(draft, one)
            draft.rename(folder)
        finally:
            shutil.rmtree(draft, ignore_errors=True)  # already renamed when all went well
        written.append(one["id"])
    return written


def _fill(folder: Path, one: Mapping[str, Any]) -> None:
    """The five files of an item whose requirements the Owner approved.

    Replays have no plan: they start at an old commit and never merge.
    """
    shown = work_plan.requirements_text(one["requirements"])
    work_items.write_file(folder / work_items.REQUEST, shown)
    work_items.store_answer(folder, "requirements", one["requirements"])
    if "base" in one:
        work_items.write_file(
            folder / replay_items.FILE,
            json.dumps({"version": 1, "base": one["base"]}) + "\n",
        )
    else:
        work_items.store_answer(folder, "plan", {"version": 1, "slices": one["slices"]})
    digest = hashlib.sha256(shown.encode()).hexdigest()
    approval = json.dumps({"version": 1, "digest": digest}) + "\n"
    work_items.write_file(folder / work_items.APPROVED, approval)


def _say(text: str) -> None:
    """One message to the Owner's terminal."""
    print(text)  # noqa: T201


def main(argv: Sequence[str] | None = None, ask: Callable[[str], str] | None = None) -> int:
    """Print every item of the set, ask the Owner once, and start them.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.
        ask: Asks the Owner a question; None asks in the terminal, and only there.

    Returns:
        0 when they were started, 1 when the Owner did not answer ``yes``, there is no terminal
        to ask in, no queue, or nothing left to start.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--set", default="first", choices=("first", "spare", "revert", "replay"))
    args = parser.parse_args(argv)
    if not (args.queue / "tasks").is_dir():
        _say("That is not the queue's folder.")
        return 1
    if ask is None and not sys.stdin.isatty():
        _say("Run this in Terminal, because it asks the Owner a question.")
        return 1
    work = args.queue / work_items.FOLDER
    items = load(TOP, args.set, lambda item: os.path.lexists(work / item))
    if not items:
        _say("Every item of this set was started before.")
        return 1
    for one in items:
        _say(f"[{one['id']}]\n{work_plan.requirements_text(one['requirements'])}")
    if (ask or input)(
        f"Approve and start these {len(items)} items? Type yes: "
    ).strip().lower() != "yes":
        _say("Nothing was started.")
        return 1
    _say(f"Started {len(start(args.queue, items))}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
