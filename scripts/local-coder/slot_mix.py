"""Break down first-pass results by risk without retaining task names.

Pure computation: no I/O, no side effects.
"""

from collections.abc import Iterable, Mapping
from fractions import Fraction

_VALID_RESULTS = frozenset(("review", "failed"))
_VALID_RISKS = frozenset(("R0", "R1", "R2"))


def _validate_pair(val: object) -> bool:
    """Return True when *val* is a pair of plain ints with valid bounds."""
    if not isinstance(val, tuple) or len(val) != 2:
        return False
    attempts, reviews = val
    if not (isinstance(attempts, int) and not isinstance(attempts, bool)):
        return False
    if not (isinstance(reviews, int) and not isinstance(reviews, bool)):
        return False
    return not (attempts < 1 or attempts > 2**63 - 1 or reviews < 0 or reviews > attempts)


def matched_quality(
    baseline: Mapping[str, tuple[int, int]],
    trial: Mapping[str, tuple[int, int]],
) -> tuple[float, float] | None:
    """Compare first-pass rates with a fixed four-worker baseline.

    Uses risk_mix results to reweight trial fractions by baseline risk shares.
    Returns (baseline_review_fraction, reweighted_trial_fraction) or None on
    any validation failure.

    Args:
        baseline: A fixed reference dict mapping risk levels to
            ``(attempts, reviews)`` pairs from the four-worker baseline.
        trial: A trial dict mapping risk levels to
            ``(attempts, reviews)`` pairs to compare against baseline.

    Returns:
        A tuple of (baseline_review_fraction, reweighted_trial_fraction)
        as floats, or None when validation fails.
    """
    if not isinstance(baseline, Mapping) or not isinstance(trial, Mapping):
        return None
    if not baseline or not trial or set(baseline.keys()) != set(trial.keys()):
        return None
    for key in baseline:
        if key not in _VALID_RISKS:
            return None
        if not _validate_pair(baseline[key]) or not _validate_pair(trial[key]):
            return None
    baseline_total_attempts = sum(Fraction(baseline[k][0]) for k in baseline)
    baseline_total_reviews = sum(Fraction(baseline[k][1]) for k in baseline)
    if baseline_total_attempts == 0:
        return None
    baseline_frac = baseline_total_reviews / baseline_total_attempts
    reweighted = Fraction(0)
    for risk in baseline:
        trial_attempts = Fraction(trial[risk][0])
        trial_reviews = Fraction(trial[risk][1])
        trial_frac = trial_reviews / trial_attempts
        baseline_share = Fraction(baseline[risk][0]) / baseline_total_attempts
        reweighted += trial_frac * baseline_share
    return float(baseline_frac), float(reweighted)


def _is_plain_positive_int(val: object) -> bool:
    """Return True when *val* is a plain int (not bool) >= 1."""
    return isinstance(val, int) and not isinstance(val, bool) and val >= 1


def _is_nonempty_str(val: object) -> bool:
    """Return True when *val* is a non-empty string."""
    return isinstance(val, str) and len(val) > 0


def _is_valid_risk(val: object) -> bool:
    """Return True when *val* is one of R0, R1 or R2."""
    return isinstance(val, str) and val in _VALID_RISKS


def _row_matches_filter(row: Mapping[str, object]) -> bool:
    """Return True when *row* has job=code, lane=local, result valid."""
    job = row.get("job")
    lane = row.get("lane")
    result_val = row.get("result")
    if not isinstance(job, str) or job != "code":
        return False
    if not isinstance(lane, str) or lane != "local":
        return False
    return isinstance(result_val, str) and result_val in _VALID_RESULTS


def _process_row(
    row: Mapping[str, object],
    seen: set[str],
    risks: Mapping[str, str],
) -> tuple[str, bool] | None:
    """Process one row for first-attempt processing.

    Returns (risk, is_review) for valid first attempts,
    None for rows to skip (missing id, missing risk, duplicate id).
    """
    task_id = row.get("id")
    if not _is_nonempty_str(task_id):
        return None
    assert isinstance(task_id, str)
    if task_id in seen:
        return None

    risk = risks.get(task_id)
    if not _is_valid_risk(risk):
        return None
    assert isinstance(risk, str)

    seen.add(task_id)
    is_review: bool = row.get("result") == "review"
    return risk, is_review


def risk_mix(
    rows: Iterable[Mapping[str, object]],
    risks: Mapping[str, str],
) -> dict[str, tuple[int, int]] | None:
    """Group first-attempt metrics by risk level.

    Consider only rows with job code, lane local and result review or failed.
    The attempt must be a plain positive integer (1 only); the row id must be
    a non-empty string and unique among counted first attempts.  Every id must
    map to R0, R1 or R2 in *risks*.

    Args:
        rows: One time window of attempt metrics.
        risks: Mapping from task id to risk level (R0, R1 or R2).

    Returns:
        A dict of observed risk levels mapped to
        ``(first_attempts, reviews_on_first_attempt)``, or None when the
        input is invalid or there are no first attempts.
    """
    seen: set[str] = set()
    risk_counts: dict[str, list[int]] = {}

    for row in rows:
        if not isinstance(row, Mapping):
            return None

        if not _row_matches_filter(row):
            continue

        attempt = row.get("attempt")
        if not _is_plain_positive_int(attempt):
            return None
        if attempt != 1:
            continue

        result = _process_row(row, seen, risks)
        if result is None:
            return None

        risk, is_review = result
        if risk not in risk_counts:
            risk_counts[risk] = [0, 0]
        risk_counts[risk][0] += 1
        if is_review:
            risk_counts[risk][1] += 1

    if not seen:
        return None

    return {k: (v[0], v[1]) for k, v in risk_counts.items()}
