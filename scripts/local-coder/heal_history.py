"""Count unique automatic interventions per root task."""

from collections.abc import Iterable
from datetime import datetime

_VALID_KINDS = frozenset({"repair_spec", "split", "retry", "backoff"})


def _validate_event(event: tuple[str, str, str]) -> tuple[str, str, str]:
    """Validate a single event tuple."""
    root_id, action_id, kind = event
    if not root_id or not root_id.strip():
        raise ValueError(f"Blank root id in event: {event}")
    if not action_id or not action_id.strip():
        raise ValueError(f"Blank action id in event: {event}")
    if kind not in _VALID_KINDS:
        raise ValueError(f"Unknown kind '{kind}' in event: {event}")
    return root_id, action_id, kind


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
    seen_actions: dict[str, tuple[str, str]] = {}
    root_actions: dict[str, set[str]] = {}

    for event in events:
        root_id, action_id, kind = _validate_event(event)
        _check_action_consistency(action_id, root_id, kind, seen_actions)
        _track_root_action(root_id, action_id, root_actions)

    return _compute_counts(seen_actions, root_actions)


def _check_action_consistency(
    action_id: str,
    root_id: str,
    kind: str,
    seen_actions: dict[str, tuple[str, str]],
) -> None:
    """Ensure action_id maps to the same root and kind."""
    if action_id in seen_actions:
        prev_root, prev_kind = seen_actions[action_id]
        if prev_root != root_id or prev_kind != kind:
            raise ValueError(
                f"Action id '{action_id}' attributed to different roots or kinds: "
                f"('{prev_root}', '{prev_kind}') and ('{root_id}', '{kind}')"
            )
    else:
        seen_actions[action_id] = (root_id, kind)


def _track_root_action(root_id: str, action_id: str, root_actions: dict[str, set[str]]) -> None:
    """Record an action under its root task."""
    if root_id not in root_actions:
        root_actions[root_id] = set()
    root_actions[root_id].add(action_id)


def _compute_counts(
    seen_actions: dict[str, tuple[str, str]],
    root_actions: dict[str, set[str]],
) -> dict[str, int]:
    """Compute intervention counts per root task."""
    result: dict[str, int] = {}
    for root_id in root_actions:
        count = 0
        for action_id in root_actions[root_id]:
            _, kind = seen_actions[action_id]
            if kind in ("repair_spec", "split"):
                count += 1
        result[root_id] = count
    return result


def case_state(source: str, events: list[str]) -> str:
    """Compute the final case state after applying a sequence of events.

    Valid sources are ``ci``, ``queue``, and ``install``.  The initial state
    is always ``open``.  Terminal states are ``flaky``, ``healed``, ``parked``,
    and ``not_reproduced``.

    In the ``awaiting_install`` state only ``install_ok``, ``install_failed``,
    ``park``, and ``not_reproduced`` are valid transitions.  Any other event
    (including ``reviewed``, ``fix_merged``, ``rerun``) raises ``ValueError``.

    Args:
        source: The case source (ci, queue, or install).
        events: A list of event strings applied in order.

    Returns:
        The final state string.

    Raises:
        ValueError: If the source is unknown, an event is invalid for the
            current state, or a terminal state is reached and more events
            follow.
    """
    if source not in ("ci", "queue", "install"):
        raise ValueError(f"Unknown source: {source}")

    state = "open"
    rerun_green_used = False
    rerun_red_used = False
    for event in events:
        if _is_terminal(state):
            raise ValueError(f"Event {event!r} after terminal state {state!r}")
        state = _transition(state, event, source, rerun_green_used, rerun_red_used)
        if event == "rerun_green":
            rerun_green_used = True
        elif event == "rerun_red":
            rerun_red_used = True
    return state


def _is_terminal(state: str) -> bool:
    """Return True if *state* is a terminal state."""
    return state in ("flaky", "healed", "parked", "not_reproduced")


def _transition(
    state: str,
    event: str,
    source: str,
    rerun_green_used: bool,
    rerun_red_used: bool,
) -> str:
    """Apply one event to *state* and return the new state.

    Raises ``ValueError`` when the event is not valid for the current state.
    """
    if state == "open":
        return _transition_open(event, source, rerun_green_used, rerun_red_used)
    if state == "awaiting_install":
        return _transition_awaiting_install(event)
    return state


def _transition_open(
    event: str,
    source: str,
    rerun_green_used: bool,
    rerun_red_used: bool,
) -> str:
    """Transition from the open state."""
    if event == "rerun_green":
        if rerun_green_used or rerun_red_used:
            raise ValueError("Duplicate rerun_green event")
        return "flaky"
    if event == "fix_merged":
        return "awaiting_install" if source == "install" else "healed"
    if event == "park":
        return "parked"
    if event == "not_reproduced":
        return "not_reproduced"
    if event == "rerun_red":
        if rerun_red_used:
            raise ValueError("Duplicate rerun_red event")
        return "open"
    if event == "reviewed":
        raise ValueError(f"Event {event!r} is not a valid transition from open")
    raise ValueError(f"Unknown event {event!r} in state open")


def _transition_awaiting_install(event: str) -> str:
    """Transition from the awaiting_install state."""
    if event == "install_ok":
        return "healed"
    if event == "install_failed":
        return "open"
    if event == "park":
        return "parked"
    if event == "not_reproduced":
        return "not_reproduced"
    raise ValueError(f"Event {event!r} is not valid while awaiting_install")


def repeated(
    history: Iterable[tuple[str, datetime]],
    current_sig: str,
    failed_at: datetime,
) -> bool:
    """Check if a matching signature appeared within the last 7 days.

    Normalizes *failed_at* and *closed_at* to UTC before subtraction.
    Validates every history entry even after a match.  Rejects
    whitespace-only signatures and any naive timestamp.

    Args:
        history: An iterable of ``(signature, closed_at)`` tuples.
        current_sig: The signature to look for in history.
        failed_at: The timestamp when the current failure occurred.

    Returns:
        True if a matching signature was found with
        ``failed_at - closed_at <= 7 days`` (inclusive).

    Raises:
        ValueError: If *current_sig* is whitespace-only, *failed_at*
            is naive, or any *closed_at* in history is naive.
    """
    from datetime import UTC as _UTC
    from datetime import timedelta as _td

    if not current_sig or not current_sig.strip():
        raise ValueError("Blank signature is not allowed")

    if failed_at.tzinfo is None:
        raise ValueError("failed_at must be an aware datetime")

    failed_utc = failed_at.astimezone(_UTC)
    threshold = _td(days=7)
    match_found = False

    for sig, closed_at in history:
        if not sig or not sig.strip():
            raise ValueError("Blank signature is not allowed")

        if closed_at.tzinfo is None:
            raise ValueError("closed_at must be an aware datetime")

        if sig == current_sig:
            closed_utc = closed_at.astimezone(_UTC)
            delta = failed_utc - closed_utc
            if delta >= _td(0) and delta <= threshold:
                match_found = True

    return match_found


def _validate_case_id(
    case_id: str,
    seen_ids: set[str],
    row: tuple[str, str, int, int | None],
) -> None:
    """Validate case_id is non-blank and not duplicated."""
    if not case_id or not case_id.strip():
        raise ValueError(f"Blank case_id in row: {row}")
    if case_id in seen_ids:
        raise ValueError(f"Duplicate case_id: {case_id}")
    seen_ids.add(case_id)


def _validate_attempts(
    attempts: int,
    row: tuple[str, str, int, int | None],
) -> None:
    """Validate attempts is a plain non-negative int."""
    if isinstance(attempts, bool) or not isinstance(attempts, int):
        raise ValueError(f"Invalid attempts in row: {row}")
    if attempts < 0:
        raise ValueError(f"Negative attempts in row: {row}")


def _validate_seconds(
    state: str,
    seconds_to_green: int | None,
    row: tuple[str, str, int, int | None],
) -> None:
    """Validate seconds_to_green matches the state."""
    if state == "healed":
        if seconds_to_green is None:
            raise ValueError(f"Healed row missing seconds_to_green: {row}")
        if isinstance(seconds_to_green, bool) or not isinstance(seconds_to_green, int):
            raise ValueError(f"Invalid seconds_to_green in row: {row}")
        if seconds_to_green < 0:
            raise ValueError(f"Negative seconds_to_green in row: {row}")
    elif seconds_to_green is not None:
        raise ValueError(f"Non-healed row with seconds_to_green: {row}")


def _validate_row(
    row: tuple[str, str, int, int | None],
    seen_ids: set[str],
) -> tuple[str, str, int, int | None]:
    """Validate a single row and return it unpacked."""
    case_id, state, attempts, seconds_to_green = row
    _validate_case_id(case_id, seen_ids, row)
    if state not in _VALID_STATES:
        raise ValueError(f"Unknown state '{state}' in row: {row}")
    _validate_attempts(attempts, row)
    _validate_seconds(state, seconds_to_green, row)
    return case_id, state, attempts, seconds_to_green


_VALID_STATES = frozenset(
    {
        "open",
        "awaiting_install",
        "healed",
        "flaky",
        "parked",
        "not_reproduced",
    }
)


def heal_metrics(
    rows: Iterable[tuple[str, str, int, int | None]],
) -> dict[str, int | float | None]:
    """Compute healing metrics from case rows.

    Each row is ``(case_id, state, attempts, seconds_to_green)``.
    Validates that case_id is non-blank (rejects whitespace-only).

    Args:
        rows: An iterable of case rows.

    Returns:
        A dict with counts per state, total attempts, healed_share,
        and median_s. healed_share is healed / (healed + flaky + parked)
        when that denominator is > 0, else None.

    Raises:
        ValueError: If any case_id is blank, attempts is invalid,
            seconds_to_green is invalid, or duplicate case_ids exist.
    """
    from statistics import median as _median

    counts: dict[str, int] = {
        "open": 0,
        "awaiting_install": 0,
        "healed": 0,
        "flaky": 0,
        "parked": 0,
        "not_reproduced": 0,
    }
    total_attempts = 0
    seen_ids: set[str] = set()
    healed_durations: list[int] = []

    for row in rows:
        _case_id, state, attempts, seconds_to_green = _validate_row(row, seen_ids)

        if state == "healed" and seconds_to_green is not None:
            healed_durations.append(seconds_to_green)

        counts[state] += 1
        total_attempts += attempts

    healed_count = counts["healed"]

    closed = healed_count + counts["flaky"] + counts["parked"]
    healed_share: float | None = None
    if closed > 0:
        healed_share = healed_count / closed

    median_s: int | float | None = None
    if healed_durations:
        median_s = _median(healed_durations)

    return {
        "open": counts["open"],
        "awaiting_install": counts["awaiting_install"],
        "healed": healed_count,
        "flaky": counts["flaky"],
        "parked": counts["parked"],
        "not_reproduced": counts["not_reproduced"],
        "attempts": total_attempts,
        "healed_share": healed_share,
        "median_s": median_s,
    }
