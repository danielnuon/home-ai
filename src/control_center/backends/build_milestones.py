"""Calculate milestone activity and completion from exact named states.

Pure function that derives the new milestone state and activity text from a
sequence of task ids, a mapping of task-id-to-queue-state, the current
milestone state, and the requested finish state.  No I/O, no external modules.
"""

from collections.abc import Mapping, Sequence

_VALID_QUEUE_STATES = frozenset({"done", "review", "running", "pending", "blocked"})
_ACTIVITY_ORDER = ("review", "running", "pending", "blocked")


def _validate_inputs(
    tasks: Sequence[str],
    states: Mapping[str, str],
) -> bool:
    """Return True when all inputs are well-formed.

    Args:
        tasks: The task ids belonging to this milestone.
        states: Queue state keyed by task id.

    Returns:
        True when there are no duplicates, no missing ids, and all
        tracked states are valid queue states.
    """
    seen: set[str] = set()
    for task_id in tasks:
        if task_id in seen:
            return False
        seen.add(task_id)
        if task_id not in states:
            return False
        if states[task_id] not in _VALID_QUEUE_STATES:
            return False
    return True


def _count_states(
    tasks: Sequence[str],
    states: Mapping[str, str],
) -> dict[str, int]:
    """Count how many tasks are in each tracked state.

    Args:
        tasks: The task ids belonging to this milestone.
        states: Queue state keyed by task id.

    Returns:
        A dict mapping each tracked state to the number of tasks in it.
    """
    counts: dict[str, int] = {
        "done": 0,
        "review": 0,
        "running": 0,
        "pending": 0,
        "blocked": 0,
    }
    for task_id in tasks:
        state = states[task_id]
        counts[state] += 1
    return counts


def _compute_activity(counts: dict[str, int], total: int) -> str:
    """Build the activity text from per-state counts.

    Args:
        counts: Per-state counts from _count_states.
        total: Total number of tasks.

    Returns:
        Activity string like ``"<done> of <total> tasks done · <n> in review"``.
    """
    done = counts["done"]
    parts: list[str] = [f"{done} of {total} tasks done"]
    for state in _ACTIVITY_ORDER:
        n = counts[state]
        if n > 0:
            parts.append(f"{n} in {state}" if state == "review" else f"{n} {state}")
    return " · ".join(parts)


def _new_state(
    counts: dict[str, int],
    total: int,
    current: str,
    finish: str,
) -> str:
    """Determine the new milestone state from counts and context.

    Args:
        counts: Per-state counts from _count_states.
        total: Total number of tasks.
        current: The current milestone state.
        finish: The requested finish state.

    Returns:
        The new milestone state string.
    """
    if counts["done"] == total:
        if finish == "done":
            return "done"
        return "verify"
    if counts["running"] > 0 or counts["review"] > 0 or counts["done"] > 0:
        return "building"
    if current == "unplanned":
        return "waiting"
    return current


def milestone_status(
    tasks: Sequence[str],
    states: Mapping[str, str],
    current: str,
    finish: str,
) -> tuple[str, str]:
    """Derive the new milestone state and activity text from exact named states.

    Args:
        tasks: Task ids belonging to this milestone.
        states: Queue state keyed by task id.
        current: The current milestone state.
        finish: The requested finish state.

    Returns:
        A pair of the new state and the activity text.
    """
    if current == "done":
        return current, ""
    if finish not in ("done", "verify"):
        return current, ""
    if not _validate_inputs(tasks, states):
        return current, ""
    total = len(tasks)
    if total == 0:
        return current, ""
    counts = _count_states(tasks, states)
    activity = _compute_activity(counts, total)
    new_state = _new_state(counts, total, current, finish)
    return new_state, activity
