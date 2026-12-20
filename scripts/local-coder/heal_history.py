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


_TERMINAL = frozenset({"flaky", "healed", "parked", "not_reproduced"})


def _check_rerun(event: str, seen_rerun_red: bool, seen_rerun_green: bool) -> tuple[bool, bool]:
    """Validate rerun events and return updated flags.

    Args:
        event: The event string.
        seen_rerun_red: Whether a rerun_red has been seen.
        seen_rerun_green: Whether a rerun_green has been seen.

    Returns:
        Tuple of (seen_rerun_red, seen_rerun_green).

    Raises:
        ValueError: On duplicate or invalid rerun.
    """
    if event == "rerun_green":
        if seen_rerun_green:
            raise ValueError("Duplicate rerun_green")
        if seen_rerun_red:
            raise ValueError("rerun_green after rerun_red is invalid")
        return seen_rerun_red, True
    if event == "rerun_red":
        if seen_rerun_red:
            raise ValueError("Duplicate rerun_red")
        return True, seen_rerun_green
    return seen_rerun_red, seen_rerun_green


def _apply_event(event: str, state: str, source: str) -> str:
    """Apply a non-rerun event and return the new state.

    Args:
        event: The event string.
        state: The current state.
        source: The failure source (ci, queue, install).

    Returns:
        The new state string.

    Raises:
        ValueError: On invalid transition or unknown event.
    """
    if event == "reviewed":
        return state
    if event == "fix_merged":
        return "awaiting_install" if source == "install" else "healed"
    if event == "install_ok":
        if state != "awaiting_install":
            raise ValueError("install_ok without awaiting_install")
        return "healed"
    if event == "install_failed":
        if state != "awaiting_install":
            raise ValueError("install_failed without awaiting_install")
        return "open"
    if event == "park":
        return "parked"
    if event == "not_reproduced":
        return "not_reproduced"
    raise ValueError(f"Unknown event: {event}")


def case_state(source: str, events: Iterable[str]) -> str:
    """Track the source-specific closing event for a recovery case.

    Processes *events* in order starting from ``open``.  Source must be one
    of ``ci``, ``queue``, or ``install``.

    Args:
        source: The failure source – ``ci``, ``queue``, or ``install``.
        events: An iterable of event strings in chronological order.

    Returns:
        The final state string: one of ``open``, ``flaky``, ``healed``,
        ``awaiting_install``, ``parked``, or ``not_reproduced``.

    Raises:
        ValueError: If *source* is unknown.
        ValueError: If an event is unknown.
        ValueError: If a duplicate rerun event is seen.
        ValueError: If ``install_ok`` occurs without ``awaiting_install``.
        ValueError: If an event occurs after a terminal state.
        ValueError: If an invalid transition is attempted.
    """
    if source not in {"ci", "queue", "install"}:
        raise ValueError(f"Unknown source: {source}")

    state: str = "open"
    seen_rerun_red = False
    seen_rerun_green = False

    for event in events:
        if state in _TERMINAL:
            raise ValueError(f"Event '{event}' after terminal state '{state}'")
        if event in ("rerun_green", "rerun_red"):
            seen_rerun_red, seen_rerun_green = _check_rerun(
                event,
                seen_rerun_red,
                seen_rerun_green,
            )
            state = "flaky" if event == "rerun_green" else "open"
        else:
            state = _apply_event(event, state, source)

    return state


_VALID_STATES = frozenset(
    {"open", "awaiting_install", "healed", "flaky", "parked", "not_reproduced"}
)
_TERMINAL_STATES = frozenset({"healed", "parked", "not_reproduced"})


def _validate_row(
    case_id: str,
    state: str,
    attempts: int,
    seconds: int | None,
    row: tuple[str, str, int, int | None],
) -> int | None:
    """Validate a single row and return seconds if healed, else None.

    Raises:
        ValueError: On any validation failure.
    """
    if not case_id:
        raise ValueError(f"Blank case_id in row: {row}")
    if state not in _VALID_STATES:
        raise ValueError(f"Unknown state '{state}' in row: {row}")
    if isinstance(attempts, bool):
        raise ValueError(f"attempts must be int not bool in row: {row}")
    if not isinstance(attempts, int) or attempts < 0:
        raise ValueError(f"Invalid attempts in row: {row}")
    if state == "healed":
        if seconds is None:
            raise ValueError(f"seconds_to_green required for healed in row: {row}")
        if isinstance(seconds, bool):
            raise ValueError(f"seconds_to_green must be int not bool in row: {row}")
        if not isinstance(seconds, int) or seconds < 0:
            raise ValueError(f"Invalid seconds_to_green in row: {row}")
        return seconds
    if seconds is not None:
        raise ValueError(f"seconds_to_green must be None for {state} in row: {row}")
    return None


def heal_metrics(
    rows: Iterable[tuple[str, str, int, int | None]],
) -> dict[str, int | float | None]:
    """Compute recovery counts and elapsed time for Jobs from normalized cases.

    Each row is ``(case_id, state, attempts, seconds_to_green)``.  Validates
    that every case_id is unique and non-blank, that attempts is a
    non-negative integer (rejecting bools), and that seconds_to_green is a
    non-negative integer only for ``healed`` rows (other states must have
    ``None``).

    Args:
        rows: An iterable of ``(case_id, state, attempts, seconds_to_green)``
            tuples.

    Returns:
        A dict with keys:

        - ``open``, ``awaiting_install``, ``healed``, ``flaky``,
          ``parked``, ``not_reproduced``: count of rows in each state
          (always present, may be 0).
        - ``attempts``: sum of all attempt counts.
        - ``healed_share``: healed / (healed + parked + not_reproduced),
          or ``None`` when no terminal cases exist.
        - ``median_s``: median of ``seconds_to_green`` for healed rows,
          or ``None`` when there are no healed rows.

    Raises:
        ValueError: If any case_id is blank.
        ValueError: If any case_id is duplicated.
        ValueError: If any state is unknown.
        ValueError: If attempts is a bool or negative.
        ValueError: If seconds_to_green is not None for a non-healed state.
        ValueError: If seconds_to_green is negative.
    """
    from statistics import median

    counts: dict[str, int] = {s: 0 for s in _VALID_STATES}
    total_attempts: int = 0
    healed_seconds: list[int] = []
    seen_ids: set[str] = set()

    for row in rows:
        case_id, state, attempts, seconds = row

        if case_id in seen_ids:
            raise ValueError(f"Duplicate case_id '{case_id}' in row: {row}")
        seen_ids.add(case_id)

        elapsed = _validate_row(case_id, state, attempts, seconds, row)
        if elapsed is not None:
            healed_seconds.append(elapsed)

        counts[state] += 1
        total_attempts += attempts

    terminal_total = counts["healed"] + counts["parked"] + counts["not_reproduced"]
    healed_share: float | None = counts["healed"] / terminal_total if terminal_total > 0 else None

    median_s: float | None = median(healed_seconds) if healed_seconds else None

    return {
        "open": counts["open"],
        "awaiting_install": counts["awaiting_install"],
        "healed": counts["healed"],
        "flaky": counts["flaky"],
        "parked": counts["parked"],
        "not_reproduced": counts["not_reproduced"],
        "attempts": total_attempts,
        "healed_share": healed_share,
        "median_s": median_s,
    }
