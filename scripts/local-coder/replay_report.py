"""Print the replay result from the queue folder.

Exit codes: 0 passed, 1 not passed or no queue, 2 not finished.
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import planner_cases
import planner_replay
import spec_check
import work_items
import work_plan

BUILT: tuple[str, ...] = ("review", "done")
STUCK: tuple[str, ...] = ("blocked", "cancelled", "superseded")


@dataclass(frozen=True)
class Outcome:
    """The result of evaluating a replayed item's outcome.

    Args:
        plan_valid: Whether every slice spec passed the plan check.
        first_try: Whether all tasks passed at the first try.
        passed: How many tasks passed at the first try.
        ended: How many tasks have ended.
    """

    plan_valid: bool
    first_try: bool
    passed: int
    ended: int


def _is_first_try(record: Mapping[str, Any]) -> bool:
    """Check if a task record passed at the first try.

    A task passed at the first try when its state is in BUILT, attempts
    is 1, and no history entry has ok false or missing without infra true.
    """
    if record.get("state") not in BUILT:
        return False
    if record.get("attempts") != 1:
        return False
    for entry in record.get("history", []):
        ok = entry.get("ok")
        infra = entry.get("infra")
        if (ok is False or ok is None) and infra is not True:
            return False
    return True


def tally(ids: Sequence[str], by_id: Mapping[str, Mapping[str, Any]]) -> tuple[int, int] | None:
    """Return (passed at first try, ended) or None while the item isn't finished.

    A task ended when its state is in STUCK.  The item is finished when every
    task ended or when any task is in STUCK (tasks after that never run).
    """
    if not ids:
        return None

    for task_id in ids:
        if task_id not in by_id:
            return None

    passed = 0
    ended = 0
    stuck_index: int | None = None

    for idx, task_id in enumerate(ids):
        record = by_id[task_id]
        state = record.get("state", "")
        is_stuck = state in STUCK
        is_ended = is_stuck or state in BUILT

        if is_ended:
            ended += 1
            if is_stuck and stuck_index is None:
                stuck_index = idx

        if _is_first_try(record):
            passed += 1

    if stuck_index is not None:
        return (passed, ended)

    if ended == len(ids):
        return (passed, ended)

    return None


def outcome(folder: Path, by_id: Mapping[str, Mapping[str, Any]]) -> Outcome | None:
    """Evaluate a replayed item's outcome, or None if not finished.

    Args:
        folder: The item's folder in the queue.
        by_id: Every task record by id.

    Returns:
        The outcome, or None while the item isn't finished.
    """
    ids = work_items.chain(folder, by_id)
    if not ids:
        plan_id = f"{folder.name}-plan"
        plan_state = by_id.get(plan_id, {}).get("state", "")
        if plan_state in ("blocked", "cancelled"):
            return Outcome(False, False, 0, 0)
        return None

    counts = tally(ids, by_id)
    if counts is None:
        return None

    shown = work_items.read_file(folder / work_items.SHOWN) or ""
    slices_list = work_items.slices(folder)
    plan_valid = True
    for _task_id, spec in work_plan.slice_specs(folder.name, shown, slices_list, fixed_risk="R2"):
        if spec_check.problems(spec, lambda _p: True):
            plan_valid = False
            break

    passed, ended = counts
    first_try = passed == len(ids)

    return Outcome(plan_valid, first_try, passed, ended)


def report(
    cases: Sequence[Mapping[str, Any]], found: Mapping[str, Outcome | None]
) -> tuple[str, int]:
    """Word the result of the ten planner replays.

    Args:
        cases: The cases from ``planner_cases.load``.
        found: The outcome of each item by case ``id``; None or missing means not finished.

    Returns:
        The text, and the exit code: 0 passed, 1 not passed, 2 not finished.
    """
    ended = [(case, one) for case in cases if (one := found.get(case["id"])) is not None]
    if len(ended) < len(cases):
        return f"Not finished: {len(ended)} of {len(cases)} items have ended.", 2
    result = planner_replay.planner_result(
        (case["past"], one.plan_valid, one.first_try, case["reference_first_pass"])
        for case, one in ended
    )
    bar = -(-result["reference"] * 4 // 5)
    lines = [
        "Passed." if result["passed"] else "Not passed.",
        f"Valid plans: {result['valid']} of {len(cases)}.",
        f"Passed at the first try: {result['planner']} items; the old specs: "
        f"{result['reference']}. The bar is 80%: {bar} items.",
        "Both sides count checks passed at attempt 1; faults found in review count on neither.",
        f"Tasks that passed at the first try: {sum(one.passed for _case, one in ended)} "
        f"of {sum(one.ended for _case, one in ended)}.",
    ]
    for case, one in ended:
        how = "first try" if one.first_try else "needed more tries or got stuck"
        lines.append(f"{case['id']}: {how if one.plan_valid else 'no valid plan'}")
    return "\n".join(lines), 0 if result["passed"] else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Print the replay result from the queue folder.

    Args:
        argv: Command-line arguments; uses sys.argv when None.

    Returns:
        Exit code: 0 passed, 1 not passed or no queue, 2 not finished.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, required=True)
    args = parser.parse_args(argv)
    queue = args.queue

    try:
        text = (queue / "status.json").read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        print("That is not the queue's folder.")  # noqa: T201
        return 1

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        print("That is not the queue's folder.")  # noqa: T201
        return 1

    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        print("That is not the queue's folder.")  # noqa: T201
        return 1

    for task in data["tasks"]:
        if not isinstance(task, dict) or "id" not in task:
            print("That is not the queue's folder.")  # noqa: T201
            return 1

    cases = planner_cases.load(Path(__file__).resolve().parents[2])

    found: dict[str, Outcome | None] = {}
    for case in cases:
        found[case["id"]] = outcome(queue / "work" / case["id"], {})

    text_out, code = report(cases, found)
    print(text_out)  # noqa: T201
    return code


if __name__ == "__main__":
    raise SystemExit(main())
