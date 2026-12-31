"""Determine the next local repair using the whole task lineage."""

from collections.abc import Iterable

from heal import next_action
from heal_history import repair_counts

_SECOND_FAILURE_CAUSES = frozenset({"steps", "no_change", "check_failed", "outside_paths"})


def proposal(
    root: str, cause: str, *, second_failure: bool, events: Iterable[tuple[str, str, str]]
) -> str:
    """Determine the next repair action for a root task failure.

    Counts unique interventions for *root* via
    :func:`heal_history.repair_counts`, then calls
    :func:`heal.next_action` with the appropriate cause.
    For a second failure of certain causes the cause is replaced with
    ``"overflow"`` so that *split* or *park* is returned.

    Args:
        root: The root task id to look up counts for.
        cause: The failure cause recorded by the queue.
        second_failure: Whether this is a second failure of steps,
            no_change, check_failed or outside_paths.
        events: An iterable of ``(root_task_id, unique_action_id, kind)``
            tuples representing the full task lineage.

    Returns:
        An action name such as ``"retry_more_steps"``, ``"split"`` or
        ``"park"``.

    Raises:
        ValueError: If *root* or *cause* is not a non-blank string,
            *second_failure* is not a bool, or the events contain
            invalid history.
    """
    if not isinstance(root, str) or not root.strip():
        raise ValueError("root must be a non-blank string")
    if not isinstance(cause, str) or not cause.strip():
        raise ValueError("cause must be a non-blank string")
    if not isinstance(second_failure, bool):
        raise ValueError("second_failure must be a bool")

    try:
        count = repair_counts(events).get(root, 0)
    except (ValueError, TypeError, AttributeError):
        # Its text repeats the event, and a queue note must not carry one.
        raise ValueError("the repair history is not valid") from None

    if second_failure and cause in _SECOND_FAILURE_CAUSES:
        return next_action("overflow", count)
    return next_action(cause, count)
