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
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import diffcheck
import work_items
import work_plan

TOP = Path(__file__).resolve().parents[2]
"""The checkout the items are checked against."""
ITEMS = "config/factory/trial_items.json"
"""``{"version": 1, "sets": {"<name>": [{"id", "requirements", "slices"}, ...]}}``."""
PATTERNS = "config/factory/protected_paths.txt"


def load(top: Path, name: str) -> list[dict[str, Any]]:
    """One set of trial items, checked as if a planner had written them.

    Args:
        top: A checkout of ``main``.
        name: The set.

    Returns:
        Per item its ``id``, ``requirements`` and ``slices``, as ``work_plan`` accepts them.

    Raises:
        ValueError: No such set, an id that is not ``work_plan.ITEM_ID``, a text or plan that
            ``work_plan`` refuses, or a slice that changes code.
    """
    sets = work_plan.read_object((top / ITEMS).read_text(encoding="utf-8"), ("version", "sets"))
    if name not in sets["sets"]:
        raise ValueError("no such set")
    patterns = diffcheck.load_patterns((top / PATTERNS).read_text(encoding="utf-8"))
    return [_checked(one, patterns, lambda p: (top / p).exists()) for one in sets["sets"][name]]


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
    queue never sees half an item.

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
    """The five files of an item whose requirements the Owner approved."""
    shown = work_plan.requirements_text(one["requirements"])
    work_items.write_file(folder / work_items.REQUEST, shown)
    work_items.store_answer(folder, "requirements", one["requirements"])
    work_items.store_answer(folder, "plan", {"version": 1, "slices": one["slices"]})
    digest = hashlib.sha256(shown.encode()).hexdigest()
    approval = json.dumps({"version": 1, "digest": digest}) + "\n"
    work_items.write_file(folder / work_items.APPROVED, approval)


def _say(text: str) -> None:
    """One message to the Owner's terminal."""
    print(text)  # noqa: T201


def main(argv: Sequence[str] | None = None, ask: Callable[[str], str] = input) -> int:
    """Print every item of the set, ask the Owner once, and start them.

    Args:
        argv: Arguments without the program name; None reads ``sys.argv``.
        ask: Asks the Owner a question.

    Returns:
        0 when they were started, 1 when the Owner did not answer ``yes`` or there is no queue.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--set", default="first", choices=("first", "revert"))
    args = parser.parse_args(argv)
    if not (args.queue / "tasks").is_dir():
        _say("That is not the queue's folder.")
        return 1
    items = load(TOP, args.set)
    for one in items:
        _say(f"[{one['id']}]\n{work_plan.requirements_text(one['requirements'])}")
    if ask(f"Approve and start these {len(items)} items? Type yes: ").strip().lower() != "yes":
        _say("Nothing was started.")
        return 1
    started = start(args.queue, items)
    _say(f"Started {len(started)}; {len(items) - len(started)} were there already.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
