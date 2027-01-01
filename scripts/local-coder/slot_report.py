"""Compare N to N+1 against the original four-worker quality baseline.

Pure computation: no I/O, no side effects, no live loading.
"""

from datetime import datetime

import agent_slots
import slot_mix
from slot_summary import Summary, _to_utc


def compare_step(
    baseline: Summary,
    previous: Summary,
    trial: Summary,
    *,
    matched: bool,
) -> str:
    """Compare an N-to-N+1 step against the four-worker baseline.

    Only proceed when the workload was human-confirmed matched (matched is
    True), the previous and trial windows have equal duration and are in
    chronological order (end of previous <= trial start), all three
    summaries are comparable, all have at least 20 completed tasks, and
    all have non-empty risk mixes.  The baseline must have exactly 4
    workers, the previous must have between 1 and 7, and the trial must
    have exactly previous.n + 1.

    Uses matched_quality from slot_mix on (baseline.mix, trial.mix) for
    the two quality fractions, and requires a non-None comparison on
    (previous.mix, trial.mix) for compatible risk classes.  Ratios
    compare trial.proxy / previous.proxy and trial.hourly / previous.hourly.
    Missing or nonpositive denominator, missing numerator, or missing
    trial.median must never permit a pass.

    Returns "more-data" for any unmet precondition.  Otherwise delegates
    to agent_slots.trial_verdict.

    Args:
        baseline: Fixed four-worker summary used as quality reference.
        previous: Summary for the N-worker reference window.
        trial: Summary for the N+1 worker trial window.
        matched: Whether the workload was human-confirmed matched.

    Returns:
        One of the verdict strings from trial_verdict, or "more-data"
        when preconditions are not met.
    """
    if not _all_prereqs_ok(baseline, previous, trial, matched):
        return "more-data"

    baseline_mix = baseline.mix
    trial_mix = trial.mix
    previous_mix = previous.mix

    if baseline_mix is None or trial_mix is None or previous_mix is None:
        return "more-data"

    baseline_quality = slot_mix.matched_quality(baseline_mix, trial_mix)
    if baseline_quality is None:
        return "more-data"
    baseline_pass, trial_pass = baseline_quality

    compatible_result = slot_mix.matched_quality(previous_mix, trial_mix)
    if compatible_result is None or not _ratios_ok(trial, previous) or trial.median is None:
        return "more-data"

    assert trial.proxy is not None
    assert previous.proxy is not None
    assert trial.hourly is not None
    assert previous.hourly is not None

    return agent_slots.trial_verdict(
        previous.n,
        trial.completed,
        True,
        trial.proxy / previous.proxy,
        trial.hourly / previous.hourly,
        baseline_pass,
        trial_pass,
        trial.median,
    )


def _all_prereqs_ok(
    baseline: Summary,
    previous: Summary,
    trial: Summary,
    matched: bool,
) -> bool:
    """Check all preconditions for compare_step.

    Args:
        baseline: Fixed four-worker summary used as quality reference.
        previous: Summary for the N-worker reference window.
        trial: Summary for the N+1 worker trial window.
        matched: Whether the workload was human-confirmed matched.

    Returns:
        True when all preconditions are satisfied.
    """
    prereqs_ok = (
        matched is True
        and type(baseline.n) is int
        and type(previous.n) is int
        and type(trial.n) is int
        and 1 <= baseline.n <= 8
        and 1 <= previous.n <= 8
        and 1 <= trial.n <= 8
        and baseline.n == 4
        and 1 <= previous.n <= 7
        and trial.n == previous.n + 1
        and baseline.comparable is True
        and previous.comparable is True
        and trial.comparable is True
        and type(baseline.completed) is int
        and type(previous.completed) is int
        and type(trial.completed) is int
        and baseline.completed >= 20
        and previous.completed >= 20
        and trial.completed >= 20
        and _mixes_nonempty(baseline, previous, trial)
        and _windows_valid(previous, trial)
    )
    return prereqs_ok


def _mixes_nonempty(
    baseline: Summary,
    previous: Summary,
    trial: Summary,
) -> bool:
    """Check all three summaries have non-empty mixes.

    Args:
        baseline: Fixed four-worker summary used as quality reference.
        previous: Summary for the N-worker reference window.
        trial: Summary for the N+1 worker trial window.

    Returns:
        True when all three have non-None, non-empty mixes.
    """
    for summary in (baseline, previous, trial):
        mix = summary.mix
        if mix is None or not mix:
            return False
    return True


def _windows_valid(previous: Summary, trial: Summary) -> bool:
    """Check that windows have equal duration and are chronological.

    Args:
        previous: The reference window summary.
        trial: The trial window summary.

    Returns:
        True when windows are valid.
    """
    prev_duration = (previous.end - previous.start).total_seconds()
    trial_duration = (trial.end - trial.start).total_seconds()
    return prev_duration == trial_duration and previous.end <= trial.start


def _ratios_ok(trial: Summary, previous: Summary) -> bool:
    """Check that proxy and hourly denominators are valid.

    Missing or nonpositive denominator, or missing numerator must not
    permit a pass.

    Args:
        trial: Summary for the N+1 worker trial window.
        previous: Summary for the N-worker reference window.

    Returns:
        True when both ratios can be computed safely.
    """
    proxy_ok = trial.proxy is not None and previous.proxy is not None and previous.proxy > 0
    hourly_ok = trial.hourly is not None and previous.hourly is not None and previous.hourly > 0
    return proxy_ok and hourly_ok


def _windows_invalid(previous: Summary, trial: Summary) -> bool:
    """Check whether previous and trial windows are invalid.

    Returns True if the windows are invalid (meaning we should return
    "more-data").  Returns False when they are valid (equal duration,
    chronological order).

    Args:
        previous: The reference window summary.
        trial: The trial window summary.

    Returns:
        True when windows are invalid, False when valid.
    """
    prev_duration = (previous.end - previous.start).total_seconds()
    trial_duration = (trial.end - trial.start).total_seconds()
    return prev_duration != trial_duration or previous.end > trial.start


def advise(  # noqa: PLR0913
    baseline: Summary,
    previous: Summary,
    trial: Summary,
    *,
    now: datetime,
    matched: bool,
    ceiling: int,
    pin: int | None,
    ready: int,
    elapsed: int,
    locked: bool,
) -> tuple[int, str]:
    """Give an offline next-count recommendation based on current evidence.

    Normalizes *now* and *trial.end* to UTC with explicit timezone,
    translating bad clock arguments to ValueError.  Only a trial whose
    end is between 0 and 600 seconds ago inclusive is considered fresh.
    Calls :func:`agent_slots.recommend` exactly once and returns its
    result unchanged.  Always passes ``current=trial.n``, *ceiling*,
    *pin*, *ready*, *elapsed*, *locked*.  For fresh evidence passes
    *trial.chat*, *trial.memory* and
    :func:`compare_step(baseline, previous, trial, matched=matched)`.
    A fresh memory or chat failure steps down even on a partial trial.
    For stale or future trial data passes unknown signals and unknown
    verdict, so it cannot change the count but a valid pin still wins.

    Args:
        baseline: Fixed four-worker summary used as quality reference.
        previous: Summary for the N-worker reference window.
        trial: Summary for the N+1 worker trial window.
        now: The current time (must be timezone-aware).
        matched: Whether the workload was human-confirmed matched.
        ceiling: Maximum agent count.
        pin: Optional pinned agent count or None.
        ready: Number of ready jobs.
        elapsed: Seconds since last change.
        locked: Whether a previous trial failed.

    Returns:
        A tuple of (new_count, reason) from agent_slots.recommend.

    Raises:
        ValueError: If *now* or *trial.end* is naive or unconvertible.
    """
    # Normalize now and trial.end to UTC, raising ValueError on bad clocks.
    now_utc = _to_utc(now)
    trial_end_utc = _to_utc(trial.end)

    # Determine freshness: end must be between 0 and 600 seconds ago inclusive.
    age_seconds = (now_utc - trial_end_utc).total_seconds()
    is_fresh = 0 <= age_seconds <= 600

    if is_fresh:
        # Fresh evidence: pass trial.chat, trial.memory, and compare_step verdict.
        verdict = compare_step(baseline, previous, trial, matched=matched)
        chat = trial.chat
        memory = trial.memory
    else:
        # Stale or future: pass unknown signals and unknown verdict.
        verdict = "unknown"
        chat = "unknown"
        memory = "unknown"

    # Call agent_slots.recommend exactly once with current=trial.n.
    return agent_slots.recommend(
        current=trial.n,
        ceiling=ceiling,
        pin=pin,
        ready=ready,
        elapsed=elapsed,
        chat=chat,
        memory=memory,
        verdict=verdict,
        locked=locked,
    )
