"""Tests for memory_signal pressure bounds with middle-sample variations."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = importlib.import_module("slot_evidence")


def _ok_samples() -> list[dict]:
    """Return two good samples with pressure_level 1 and equal swap."""
    return [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]


def _ok_attempts() -> list[dict]:
    """Return one valid attempt with zero counters."""
    return [{"oom_kills": 0, "exit_137": 0}]


def _samples_iterator(samples: list[dict]):
    """Yield samples one at a time as an iterator."""
    yield from samples


def _attempts_iterator(attempts: list[dict]):
    """Yield attempts one at a time as an iterator."""
    yield from attempts


def test_pressure_level_2_in_middle_yields_pressure() -> None:
    """A middle sample with pressure_level 2 returns pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "pressure"


def test_pressure_level_4_in_middle_yields_pressure() -> None:
    """A middle sample with pressure_level 4 returns pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 4, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "pressure"


def test_pressure_level_3_in_middle_yields_unknown() -> None:
    """A middle sample with pressure_level 3 is invalid and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 3, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_level_5_in_middle_yields_unknown() -> None:
    """A middle sample with pressure_level 5 is invalid and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 5, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_level_6_in_middle_yields_unknown() -> None:
    """A middle sample with pressure_level 6 is invalid and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 6, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_level_4_0_in_middle_yields_unknown() -> None:
    """A float pressure_level 4.0 is not an int and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 4.0, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_level_true_in_middle_yields_unknown() -> None:
    """A bool pressure_level True is invalid and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": True, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_level_string_4_in_middle_yields_unknown() -> None:
    """A string pressure_level '4' is invalid and yields unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": "4", "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "unknown"


def test_pressure_4_with_no_attempts_yields_pressure() -> None:
    """Pressure level 4 with no attempts still returns pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 4, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert (
        slot_evidence.memory_signal(_samples_iterator(samples), _attempts_iterator([]))
        == "pressure"
    )


def test_pressure_wins_over_preceding_incomplete_sample() -> None:
    """Pressure signal wins over a preceding incomplete sample."""
    samples = [
        {"swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "pressure"


def test_pressure_wins_over_following_incomplete_sample() -> None:
    """Pressure signal wins over a following incomplete sample."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 100},
        {"swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(_samples_iterator(samples), _ok_attempts()) == "pressure"
