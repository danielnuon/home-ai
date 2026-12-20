"""Track a slice's progress through its milestone events."""

from collections.abc import Iterable

# Ordered milestones: each event name maps to the next stage.
_MILESTONES: list[tuple[str, str]] = [
    ("interface_merged", "tests"),
    ("tests_red", "code"),
    ("code_ready", "verify"),
    ("checks_passed", "review"),
    ("review_approved", "integrate"),
    ("merged", "install"),
    ("installed", "validate"),
    ("validated", "done"),
]

# Build lookup: event -> next_stage
_EVENT_TO_STAGE: dict[str, str] = dict(_MILESTONES)

# Ordered list of stages for validation
_STAGES: list[str] = [
    "interface",
    "tests",
    "code",
    "verify",
    "review",
    "integrate",
    "install",
    "validate",
    "done",
]

# All possible stages including parked
_ALL_STAGES: list[str] = [*_STAGES, "parked"]


def slice_stage(events: Iterable[str]) -> str:
    """Fold a single slice's recorded milestones in chronological order.

    Starting at the *interface* stage, each confirmed event advances the
    slice to the next stage.  A *review_changes* event at the *review*
    stage returns the slice to *code*.  A *parked* event at any
    non-terminal stage transitions to *parked*.

    Args:
        events: An iterable of event name strings in chronological order.

    Returns:
        The final stage string after consuming all events.

    Raises:
        ValueError: On an unknown event, a repeated event, or an
            out-of-order event (including anything after *done* or
            *parked*).
    """
    stage: str = "interface"
    seen: set[str] = set()

    for event in events:
        if stage in {"done", "parked"}:
            raise ValueError(f"event {event!r} after terminal stage {stage!r}")

        if event == "review_changes":
            if stage == "review":
                stage = "code"
                seen.clear()
            else:
                raise ValueError(f"event {event!r} not valid at stage {stage!r}")
            continue

        if event == "parked":
            stage = "parked"
            continue

        if event in seen:
            raise ValueError(f"repeated event {event!r}")

        if event not in _EVENT_TO_STAGE:
            raise ValueError(f"unknown event {event!r}")

        # Verify the event is valid for the current stage
        current_idx = _STAGES.index(stage)
        if _MILESTONES[current_idx][0] != event:
            raise ValueError(f"event {event!r} is out of order at stage {stage!r}")

        seen.add(event)
        stage = _EVENT_TO_STAGE[event]

    return stage


def work_summary(
    histories: Iterable[tuple[str, Iterable[str]]],
) -> dict[str, int]:
    """Count confirmed slice milestones for each work item.

    For every (slice_id, events) pair in *histories*, calls
    :func:`slice_stage` to determine the final stage, then counts how
    many slices landed in each stage.  Always returns a dict with a
    ``total`` key and one key per stage in ``_ALL_STAGES``, even when
    the count is zero.

    Args:
        histories: An iterable of (slice_id, events) tuples.  *events*
            is an iterable of event name strings in chronological order.

    Returns:
        A dict mapping each stage name (plus ``total``) to the count of
        slices that ended in that stage.

    Raises:
        ValueError: On a duplicate slice_id, a blank slice_id, or any
            invalid event sequence propagated from :func:`slice_stage`.
    """
    counts: dict[str, int] = {stage: 0 for stage in _ALL_STAGES}
    counts["total"] = 0
    seen_ids: set[str] = set()

    for slice_id, events in histories:
        if not slice_id or slice_id.isspace():
            raise ValueError("blank slice id")
        if slice_id in seen_ids:
            raise ValueError(f"duplicate slice id {slice_id!r}")
        seen_ids.add(slice_id)

        final_stage = slice_stage(events)
        counts[final_stage] += 1
        counts["total"] += 1

    return counts


def review_summary(
    histories: Iterable[tuple[str, Iterable[str]]],
) -> dict[str, int]:
    """Count rework rounds and review status for each work item.

    For every (slice_id, events) pair in *histories*, counts the total
    number of *review_changes* events, how many slices are currently at
    the *review* stage, how many have been revised at least once, the
    maximum number of review rounds any single slice has gone through,
    and how many parked slices have had at least one review_changes.
    Uses :func:`slice_stage` to validate event order.

    Args:
        histories: An iterable of (slice_id, events) tuples.  *events*
            is an iterable of event name strings in chronological order.

    Returns:
        A dict with keys ``slices``, ``pending``, ``findings_rounds``,
        ``revised``, ``max_rounds``, and ``parked_after_changes``.

    Raises:
        ValueError: On a duplicate slice_id, a blank slice_id, or any
            invalid event sequence propagated from :func:`slice_stage`.
    """
    total_slices: int = 0
    pending: int = 0
    findings_rounds: int = 0
    revised: int = 0
    max_rounds: int = 0
    parked_after_changes: int = 0
    seen_ids: set[str] = set()

    for slice_id, events in histories:
        if not slice_id or slice_id.isspace():
            raise ValueError("blank slice id")
        if slice_id in seen_ids:
            raise ValueError(f"duplicate slice id {slice_id!r}")
        seen_ids.add(slice_id)

        # Count review_changes events for this slice
        events_list = list(events)
        rounds = events_list.count("review_changes")
        findings_rounds += rounds
        if rounds > 0:
            revised += 1
        max_rounds = max(max_rounds, rounds)

        final_stage = slice_stage(events_list)
        if final_stage == "review":
            pending += 1
        if final_stage == "parked" and rounds > 0:
            parked_after_changes += 1

        total_slices += 1

    return {
        "slices": total_slices,
        "pending": pending,
        "findings_rounds": findings_rounds,
        "revised": revised,
        "max_rounds": max_rounds,
        "parked_after_changes": parked_after_changes,
    }
