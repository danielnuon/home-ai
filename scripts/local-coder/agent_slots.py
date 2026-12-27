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


def _check_int(name: str, value: object) -> int:
    """Check value is a plain int, raising ValueError otherwise.

    Args:
        name: Argument name for error messages.
        value: The value to check.

    Returns:
        The validated int value.

    Raises:
        ValueError: If value is not a plain int.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} must be a plain int")
    return value


def _check_non_neg_int(name: str, value: int) -> int:
    """Check value is a non-negative int, raising ValueError otherwise.

    Args:
        name: Argument name for error messages.
        value: The value to check.

    Returns:
        The validated int value.

    Raises:
        ValueError: If value is negative.
    """
    if value < 0:
        raise ValueError(f"{name} must be non-negative")
    return value


def _check_bool(name: str, value: object) -> bool:
    """Check value is a bool, raising ValueError otherwise.

    Args:
        name: Argument name for error messages.
        value: The value to check.

    Returns:
        The validated bool value.

    Raises:
        ValueError: If value is not a bool.
    """
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool")
    return value


def _validate_args(  # noqa: PLR0913,PLR0917
    current: int,
    ceiling: int,
    pin: int | None,
    ready: int,
    elapsed: int,
    locked: bool,
) -> None:
    """Validate scalar arguments for recommend, raising ValueError on bad input.

    Args:
        current: Current agent count.
        ceiling: Maximum agent count.
        pin: Optional pinned agent count.
        ready: Number of ready jobs.
        elapsed: Seconds since last change.
        locked: Whether a previous trial failed.

    Raises:
        ValueError: If any argument has an invalid type or value.
    """
    current = _check_int("current", current)
    ceiling = _check_int("ceiling", ceiling)
    if not (1 <= current <= 8):
        raise ValueError("current must be between 1 and 8")
    if not (current <= ceiling <= 8):
        raise ValueError("ceiling must be between current and 8")
    if pin is not None:
        pin = _check_int("pin", pin)
        if not (1 <= pin <= ceiling):
            raise ValueError("pin must be between 1 and ceiling")
    ready = _check_non_neg_int("ready", _check_int("ready", ready))
    elapsed = _check_non_neg_int("elapsed", _check_int("elapsed", elapsed))
    _check_bool("locked", locked)


def _step_down(current: int) -> int:
    """Return max(1, current - 1) for a step-down action.

    Args:
        current: Current agent count.

    Returns:
        The new agent count after stepping down by one.
    """
    return max(1, current - 1)


def _classify(current: int, memory: str, chat: str, verdict: str) -> tuple[int, str]:
    """Classify the action based on memory, chat, and verdict.

    Returns (new_count, reason) for step-down or evidence cases.

    Args:
        current: Current agent count.
        memory: Memory status.
        chat: Chat status.
        verdict: Trial verdict.

    Returns:
        A tuple of (new_count, reason) or None if no classification matched.
    """
    # Memory or chat issues (memory first)
    if memory in ("pressure", "kill", "swap"):
        return (_step_down(current), "memory")
    if chat == "slow":
        return (_step_down(current), "chat")
    # Verdict issues
    if verdict in ("stream", "quality", "hourly", "speed"):
        return (_step_down(current), verdict)
    # Evidence: non-ok but not a specific reason
    if chat != "ok" or memory != "ok" or verdict != "pass":
        return (current, "evidence")
    return None


def _hold_reason(
    current: int,
    locked: bool,
    elapsed: int,
    ready: int,
    ceiling: int,
) -> tuple[int, str] | None:
    """Determine hold reason if no step-down or evidence applies.

    Args:
        current: Current agent count.
        locked: Whether a previous trial failed.
        elapsed: Seconds since last change.
        ready: Number of ready jobs.
        ceiling: Maximum agent count.

    Returns:
        A tuple of (current, reason) or None if no hold reason matched.
    """
    if locked:
        return (current, "locked")
    if elapsed < 1800:
        return (current, "cooldown")
    if ready == 0:
        return (current, "idle")
    if current == ceiling:
        return (current, "ceiling")
    return None


def recommend(  # noqa: PLR0913,PLR0917
    current: int,
    ceiling: int,
    pin: int | None,
    ready: int,
    elapsed: int,
    chat: str,
    memory: str,
    verdict: str,
    locked: bool,
) -> tuple[int, str]:
    """Recommend a single worker step with manual settings taking precedence.

    Args:
        current: Current agent count, a plain int from 1 to ceiling.
        ceiling: Maximum agent count, a plain int from current to 8.
        pin: Optional pinned agent count, a plain int from 1 to ceiling or None.
        ready: Number of ready jobs, a non-negative plain int.
        elapsed: Seconds since last change, a non-negative plain int.
        chat: Chat status, one of 'ok', 'slow', or other.
        memory: Memory status, one of 'ok', 'pressure', 'kill', 'swap', or other.
        verdict: Trial verdict, one of 'pass', 'stream', 'quality', 'hourly',
            'speed', or other.
        locked: Whether a previous trial failed (affects hold reason).

    Returns:
        A tuple of (new_count, reason) where reason is one of:
        'pinned', 'memory', 'chat', 'stream', 'quality', 'hourly',
        'speed', 'evidence', 'locked', 'cooldown', 'idle', 'ceiling',
        'trial'.

    Raises:
        ValueError: If any argument has an invalid type or value.
    """
    _validate_args(current, ceiling, pin, ready, elapsed, locked)

    # Rule 1: valid pin wins
    if pin is not None:
        return (pin, "pinned")

    # Rule 2/3/4: classify based on memory, chat, verdict
    classified = _classify(current, memory, chat, verdict)
    if classified is not None:
        return classified

    # Rule 5: hold reasons (ordered by priority)
    hold = _hold_reason(current, locked, elapsed, ready, ceiling)
    if hold is not None:
        return hold

    # Rule 6: trial
    return (current + 1, "trial")
