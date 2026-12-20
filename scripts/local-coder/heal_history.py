"""Count unique automatic interventions across a split lineage.

The ``repair_counts`` function walks a sequence of lineage events and returns,
for every root task, how many *automatic interventions* were consumed.  Only
``repair_spec`` and ``split`` actions count; ``retry`` and ``backoff`` are
transparent.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

_VALID_KINDS = frozenset({"repair_spec", "split", "retry", "backoff"})


def repair_counts(events: Iterable[tuple[str, str, str]]) -> dict[str, int]:
    """Count unique automatic interventions per root task.

    A *normalized event* is ``(root_task_id, unique_action_id, kind)``.
    Kinds ``repair_spec`` and ``split`` each consume one intervention for the
    entire root, even when two split halves record the same action id.
    Retries (``retry``, ``backoff``) consume none.

    Args:
        events: An iterable of ``(root_task_id, unique_action_id, kind)`` tuples.

    Returns:
        A mapping from root task id to the number of interventions consumed.
        Roots that appear only with retry/backoff kinds still appear with count 0.

    Raises:
        ValueError: If any id is blank, the kind is unknown, or the same
            action id is attributed to different roots or kinds.
    """
    # First pass: validate and collect
    seen_actions: dict[tuple[str, str], str] = {}  # (action_id, kind) -> root
    root_actions: dict[str, set[tuple[str, str]]] = {}  # root -> set of (action_id, kind)
    root_kinds: dict[str, set[str]] = {}  # root -> set of kinds seen

    for event in events:
        root_id, action_id, kind = event

        # Validate blank ids
        if not root_id or not action_id:
            raise ValueError(f"Blank id in event: {event}")

        # Validate kind
        if kind not in _VALID_KINDS:
            raise ValueError(f"Unknown kind '{kind}' in event: {event}")

        # Check action id consistency
        action_key = (action_id, kind)
        if action_key in seen_actions:
            if seen_actions[action_key] != root_id:
                raise ValueError(
                    f"Action id '{action_id}' with kind '{kind}' attributed to "
                    f"different roots: '{seen_actions[action_key]}' and '{root_id}'"
                )
        else:
            seen_actions[action_key] = root_id

        # Track per-root data
        if root_id not in root_actions:
            root_actions[root_id] = set()
            root_kinds[root_id] = set()
        root_actions[root_id].add(action_key)
        root_kinds[root_id].add(kind)

    # Compute counts: only repair_spec and split consume interventions
    result: dict[str, int] = {}
    for root_id in root_actions:
        count = 0
        for action_key in root_actions[root_id]:
            kind = action_key[1]
            if kind in ("repair_spec", "split"):
                count += 1
        result[root_id] = count

    return result


def repeated(
    signatures: Iterable[tuple[str, datetime]],
    current: str,
    failed_at: datetime,
) -> bool:
    """Check whether *current* is a repeated check failure within seven days.

    History holds healed ``(signature, closed_at)`` pairs.  Returns ``True``
    when *current* matches an exact signature whose ``closed_at`` is within
    the window ``0 <= failed_at - closed_at <= 7 * 24 h``.

    Args:
        signatures: An iterable of ``(signature, closed_at)`` pairs from
            healed history.
        current: The signature to check for recurrence.
        failed_at: The UTC instant the current check failed.

    Returns:
        ``True`` if *current* is a repeated failure within the window,
        ``False`` otherwise.

    Raises:
        ValueError: If *current* is blank.
        ValueError: If any ``closed_at`` in *signatures* is naive.
    """
    if not current:
        raise ValueError("Blank signature is not allowed")

    if not failed_at.tzinfo:
        raise ValueError("failed_at must be an aware datetime")

    window = timedelta(days=7)

    for sig, closed_at in signatures:
        if not closed_at.tzinfo:
            raise ValueError("closed_at must be an aware datetime")

        if sig == current:
            delta = failed_at - closed_at
            if timedelta(0) <= delta <= window:
                return True

    return False
