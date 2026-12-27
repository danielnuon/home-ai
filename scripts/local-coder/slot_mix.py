"""Break down first-pass results by risk without retaining task names.

Pure computation: no I/O, no side effects.
"""

from collections.abc import Iterable, Mapping

_VALID_RESULTS = frozenset(("review", "failed"))
_VALID_RISKS = frozenset(("R0", "R1", "R2"))

_RETRY = object()


def _is_valid_row(row: object) -> bool:
    """Return True when *row* is a valid code/local/review-or-failed row."""
    if not isinstance(row, Mapping):
        return False
    return (
        row.get("job") == "code"
        and row.get("lane") == "local"
        and row.get("result") in _VALID_RESULTS
    )


def _is_plain_positive_int(val: object) -> bool:
    """Return True when *val* is a plain int (not bool) >= 1."""
    return isinstance(val, int) and not isinstance(val, bool) and val >= 1


def _is_first_attempt(val: object) -> bool:
    """Return True when *val* is a plain int equal to 1."""
    return isinstance(val, int) and not isinstance(val, bool) and val == 1


def _is_nonempty_str(val: object) -> bool:
    """Return True when *val* is a non-empty string."""
    return isinstance(val, str) and len(val) > 0


def _is_valid_risk(val: object) -> bool:
    """Return True when *val* is one of R0, R1 or R2."""
    return val in _VALID_RISKS


def _process_row(
    row: Mapping[str, object], risks: Mapping[str, str], seen: set[str]
) -> tuple[str, bool] | object | None:
    """Process a single row.

    Returns (risk, is_review) for valid first attempts,
    None for invalid rows, or _RETRY for non-first-attempts.
    """
    if not _is_valid_row(row):
        return None
    attempt = row.get("attempt")
    if not _is_plain_positive_int(attempt):
        return None
    if _is_first_attempt(attempt):
        task_id = row["id"]
        if _is_nonempty_str(task_id) and task_id not in seen:
            risk = risks.get(task_id)
            if _is_valid_risk(risk):
                seen.add(task_id)
                return risk, row["result"] == "review"
        return None
    return _RETRY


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
        result = _process_row(row, risks, seen)
        if result is _RETRY:
            continue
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

    return {k: tuple(v) for k, v in risk_counts.items()}
