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
