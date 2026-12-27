"""Offline tests for slot_evidence.memory_signal."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")


def test_empty_samples_and_attempts_returns_unknown() -> None:
    """Empty input has no rows so the result is unknown."""
    assert slot_evidence.memory_signal([], []) == "unknown"


def test_single_valid_sample_returns_unknown() -> None:
    """Fewer than two valid samples yields unknown."""
    samples = [{"pressure_level": 1, "swap_used_mb": 100}]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_pressure_warning_returns_pressure() -> None:
    """pressure_level 2 triggers pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "pressure"


def test_pressure_critical_returns_pressure() -> None:
    """pressure_level 4 triggers pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 4, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "pressure"


def test_pressure_critical_before_warning_same_result() -> None:
    """Known alarms take precedence over unknowns regardless of row order."""
    samples = [
        {"pressure_level": 4, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "pressure"


def test_oom_kill_returns_kill() -> None:
    """Positive oom_kills triggers kill."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 1, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "kill"


def test_exit_137_returns_kill() -> None:
    """Positive exit_137 triggers kill."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 1}]
    assert slot_evidence.memory_signal(samples, attempts) == "kill"


def test_pressure_takes_precedence_over_kill() -> None:
    """Pressure is checked before kill."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 1, "exit_137": 1}]
    assert slot_evidence.memory_signal(samples, attempts) == "pressure"


def test_swap_increase_returns_swap() -> None:
    """Swap increase over preceding valid swap sample triggers swap."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 150},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "swap"


def test_swap_falling_then_growth_over_preceding_returns_swap() -> None:
    """Falling swap then growth over preceding value triggers swap."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 200},
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 150},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "swap"


def test_swap_increase_after_decrease_returns_swap() -> None:
    """Swap increase after a decrease triggers swap."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 200},
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "swap"


def test_bool_pressure_level_is_unknown() -> None:
    """Boolean pressure_level is treated as unknown."""
    samples = [
        {"pressure_level": True, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_bool_swap_used_mb_is_unknown() -> None:
    """Boolean swap_used_mb is treated as unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": True},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_none_fields_are_unknown() -> None:
    """Missing or None fields yield unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": None},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_nan_swap_is_unknown() -> None:
    """NaN swap_used_mb is treated as unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": float("nan")},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_missing_fields_in_samples_are_unknown() -> None:
    """Missing pressure_level or swap_used_mb yields unknown."""
    samples = [
        {"swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_malformed_row_is_unknown() -> None:
    """A non-mapping row is treated as unknown."""
    samples = ["not a mapping"]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_zero_oom_and_exit_with_no_swap_increase_is_ok() -> None:
    """Zero oom_kills and exit_137 and no swap increase is ok."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "ok"


def test_no_samples_with_attempts_returns_unknown() -> None:
    """No samples yields unknown even with attempts."""
    samples = []
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_kill_in_row_with_unrelated_unknown_field() -> None:
    """An unrelated unknown field in a row does not affect decision."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    attempts = [{"oom_kills": 1, "exit_137": 0, "unrelated_field": "garbage"}]
    assert slot_evidence.memory_signal(samples, attempts) == "kill"


def test_swap_equal_to_prev_is_not_increase() -> None:
    """Swap equal to previous is not an increase."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "ok"


def test_swap_decreasing_is_not_increase() -> None:
    """Swap decrease is not an increase."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 150},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "ok"


def test_one_shot_input() -> None:
    """The function should consume rows once via a single-use iterator."""

    def gen_samples() -> dict:
        yield {"pressure_level": 1, "swap_used_mb": 100}
        yield {"pressure_level": 1, "swap_used_mb": 100}

    def gen_attempts() -> dict:
        yield {"oom_kills": 0, "exit_137": 0}

    assert slot_evidence.memory_signal(gen_samples(), gen_attempts()) == "ok"


def test_negative_pressure_level_is_unknown() -> None:
    """Negative pressure_level is unknown."""
    samples = [
        {"pressure_level": -1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 110},
    ]
    attempts = [{"oom_kills": 0, "exit_137": 0}]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_no_attempts_returns_unknown() -> None:
    """No attempts yields unknown even with valid samples."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, []) == "unknown"
