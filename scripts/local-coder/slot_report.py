"""Compare N to N+1 against the original four-worker quality baseline.

Pure computation: no I/O, no side effects, no live loading.
"""

import agent_slots
import slot_mix
from slot_summary import Summary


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
        matched
        and baseline.n == 4
        and 1 <= previous.n <= 7
        and trial.n == previous.n + 1
        and baseline.comparable
        and previous.comparable
        and trial.comparable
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
