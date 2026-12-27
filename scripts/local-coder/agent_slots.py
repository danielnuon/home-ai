"""Agent-slot trial verdict computation for N-to-N+1 step decisions.

Provides a single pure-computation function that judges whether an N-to-N+1
scaling step should pass based on comparable first-attempt window measurements.
No live changes, no I/O, no state.
"""

from decimal import Decimal, InvalidOperation
from math import isfinite


def _is_valid_number(value: object, allow_bool: bool = False) -> bool:
    """Return True if *value* is a finite non-negative int or float.

    Args:
        value: The value to check.
        allow_bool: If False (default), reject bools even though they are ints.

    Returns:
        True if the value is a valid number.
    """
    if allow_bool and isinstance(value, bool):
        return True
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    if not isfinite(value):
        return False
    return not value < 0


def trial_verdict(  # noqa: PLR0913,PLR0912,PLR0911,C901,PLR0917
    n: int,
    completed: int,
    comparable: bool,
    speed_ratio: float,
    hourly_ratio: float,
    baseline_pass: float,
    trial_pass: float,
    median_tps: float,
) -> str:
    """Judge an N-to-N+1 step using comparable first-attempt window measurements.

    Args:
        n: Current agent count, a plain int from 1 to 7.
        completed: Number of completed tasks, a plain int >= 0.
        comparable: Whether the comparison window is valid (actual bool).
        speed_ratio: Trial tokens-per-second divided by previous reference.
        hourly_ratio: Trial accepted-per-hour divided by previous reference.
        baseline_pass: Fixed four-worker baseline pass rate (<= 1).
        trial_pass: Trial window pass rate (<= 1).
        median_tps: Median decode speed per stream in tokens/s.

    Returns:
        One of: 'unknown', 'more-data', 'stream', 'quality', 'hourly',
        'speed', 'pass'.
    """
    # Validate n: must be a plain int from 1 to 7
    if not isinstance(n, int) or isinstance(n, bool):
        return "unknown"
    if not (1 <= n <= 7):
        return "unknown"

    # Validate completed: must be a plain int >= 0
    if not isinstance(completed, int) or isinstance(completed, bool):
        return "unknown"
    if completed < 0:
        return "unknown"

    # Validate comparable: must be an actual bool
    if not isinstance(comparable, bool):
        return "unknown"

    # Validate all float args: finite non-negative, no bools
    for _arg_val in (speed_ratio, hourly_ratio, baseline_pass, trial_pass, median_tps):
        if not _is_valid_number(_arg_val, allow_bool=False):
            return "unknown"

    # Pass rates must be <= 1
    if baseline_pass > 1.0 or trial_pass > 1.0:
        return "unknown"

    # Need comparable data and sufficient samples
    if not comparable or completed < 20:
        return "more-data"

    # Check speed-per-agent threshold
    if median_tps < 15:
        return "stream"

    # Check quality using Decimal for precise boundary comparison
    try:
        trial_d = Decimal(str(trial_pass))
        baseline_d = Decimal(str(baseline_pass))
        threshold_d = Decimal("0.05")
    except (InvalidOperation, ValueError):
        return "unknown"

    if trial_d < baseline_d - threshold_d:
        return "quality"

    # Check hourly ratio
    if hourly_ratio < 1:
        return "hourly"

    # Check speed ratio: must be >= 1 + 0.5/n
    speed_threshold = 1.0 + 0.5 / n
    if speed_ratio < speed_threshold:
        return "speed"

    return "pass"
