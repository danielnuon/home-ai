"""Agent-slot trial verdict computation for N-to-N+1 step decisions.

Provides a single pure-computation function that judges whether an N-to-N+1
scaling step should pass based on comparable first-attempt window measurements.
No live changes, no I/O, no state.
"""

import sys
from decimal import Decimal, InvalidOperation
from math import isfinite


def _is_valid_number(value: object) -> bool:
    """Return True if *value* is a finite non-negative int or float.

    Args:
        value: The value to check.

    Returns:
        True if the value is a valid number.
    """
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    if isinstance(value, int) and (value > sys.float_info.max or value < 0):
        return False
    if not isfinite(value):
        return False
    return not value < 0


class _VerdictInputs:
    """Inputs for trial_verdict helpers."""

    comparable: bool
    completed: int
    median_tps: float
    trial_pass: float
    baseline_pass: float
    hourly_ratio: float
    n: int
    speed_ratio: float


def _validate_n(n: object) -> bool:
    """Check n is a plain int from 1 to 7.

    Args:
        n: The value to check.

    Returns:
        True if n is valid.
    """
    if not isinstance(n, int) or isinstance(n, bool):
        return False
    return 1 <= n <= 7


def _validate_completed(completed: object) -> bool:
    """Check completed is a plain int >= 0.

    Args:
        completed: The value to check.

    Returns:
        True if completed is valid.
    """
    if not isinstance(completed, int) or isinstance(completed, bool):
        return False
    return completed >= 0


def _validate_comparable(comparable: object) -> bool:
    """Check comparable is an actual bool.

    Args:
        comparable: The value to check.

    Returns:
        True if comparable is valid.
    """
    return isinstance(comparable, bool)


def _validate_floats(
    speed_ratio: float,
    hourly_ratio: float,
    baseline_pass: float,
    trial_pass: float,
    median_tps: float,
) -> bool:
    """Check all float args are finite non-negative, no bools.

    Args:
        speed_ratio: Trial tokens-per-second divided by previous reference.
        hourly_ratio: Trial accepted-per-hour divided by previous reference.
        baseline_pass: Fixed four-worker baseline pass rate (<= 1).
        trial_pass: Trial window pass rate (<= 1).
        median_tps: Median decode speed per stream in tokens/s.

    Returns:
        True if all float values are valid.
    """
    for _arg_val in (speed_ratio, hourly_ratio, baseline_pass, trial_pass, median_tps):
        if not _is_valid_number(_arg_val):
            return False
    return not (baseline_pass > 1.0 or trial_pass > 1.0)


def _check_data_sufficient(
    comparable: bool,
    completed: int,
) -> str | None:
    """Check whether we have enough comparable data.

    Args:
        comparable: Whether the comparison window is valid.
        completed: Number of completed tasks.

    Returns:
        'more-data' if insufficient, else None.
    """
    if not comparable or completed < 20:
        return "more-data"
    return None


def _check_median_tps(median_tps: float) -> str | None:
    """Check median tps threshold.

    Args:
        median_tps: Median decode speed per stream in tokens/s.

    Returns:
        'stream' if below threshold, else None.
    """
    if median_tps < 15:
        return "stream"
    return None


def _check_quality(
    trial_pass: float,
    baseline_pass: float,
) -> str | None:
    """Check quality using Decimal for precise boundary comparison.

    Args:
        trial_pass: Trial window pass rate (<= 1).
        baseline_pass: Fixed four-worker baseline pass rate (<= 1).

    Returns:
        'quality' if below threshold, else None or 'unknown' on error.
    """
    try:
        trial_d = Decimal(str(trial_pass))
        baseline_d = Decimal(str(baseline_pass))
        threshold_d = Decimal("0.05")
    except (InvalidOperation, ValueError):
        return "unknown"

    if trial_d < baseline_d - threshold_d:
        return "quality"
    return None


def _check_hourly(hourly_ratio: float) -> str | None:
    """Check hourly ratio threshold.

    Args:
        hourly_ratio: Trial accepted-per-hour divided by previous reference.

    Returns:
        'hourly' if below threshold, else None.
    """
    if hourly_ratio < 1:
        return "hourly"
    return None


def _check_speed(n: int, speed_ratio: float) -> str | None:
    """Check speed ratio threshold.

    Args:
        n: Current agent count.
        speed_ratio: Trial tokens-per-second divided by previous reference.

    Returns:
        'speed' if below threshold, else None.
    """
    speed_threshold = 1.0 + 0.5 / n
    if speed_ratio < speed_threshold:
        return "speed"
    return None


def _verdict_from_inputs(inputs: _VerdictInputs) -> str:
    """Compute the trial verdict from validated inputs.

    Args:
        inputs: The validated trial inputs.

    Returns:
        One of: 'more-data', 'stream', 'quality', 'hourly', 'speed', 'pass'.
    """
    result = _check_data_sufficient(inputs.comparable, inputs.completed)
    if result is not None:
        return result

    result = _check_median_tps(inputs.median_tps)
    if result is not None:
        return result

    result = _check_quality(inputs.trial_pass, inputs.baseline_pass)
    if result is not None:
        return result

    result = _check_hourly(inputs.hourly_ratio)
    if result is not None:
        return result

    result = _check_speed(inputs.n, inputs.speed_ratio)
    if result is not None:
        return result

    return "pass"


def trial_verdict(  # noqa: PLR0913,PLR0917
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
    if not _validate_n(n):
        return "unknown"
    if not _validate_completed(completed):
        return "unknown"
    if not _validate_comparable(comparable):
        return "unknown"
    if not _validate_floats(speed_ratio, hourly_ratio, baseline_pass, trial_pass, median_tps):
        return "unknown"

    inputs = _VerdictInputs()
    inputs.comparable = comparable
    inputs.completed = completed
    inputs.median_tps = median_tps
    inputs.trial_pass = trial_pass
    inputs.baseline_pass = baseline_pass
    inputs.hourly_ratio = hourly_ratio
    inputs.n = n
    inputs.speed_ratio = speed_ratio

    return _verdict_from_inputs(inputs)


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


def _classify(current: int, memory: str, chat: str, verdict: str) -> tuple[int, str] | None:
    """Classify the action based on memory, chat, and verdict.

    Returns (new_count, reason) for step-down or evidence cases, or None if all signals are good.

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

    Invalid argument types or values result in ValueError from _validate_args.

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
