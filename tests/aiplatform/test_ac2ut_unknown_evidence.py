"""Tests for memory_signal returning unknown from malformed samples and attempts."""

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


def test_ok_base_case() -> None:
    """Two valid samples and a valid zero-kill attempt yield ok."""
    assert slot_evidence.memory_signal(_ok_samples(), _ok_attempts()) == "ok"


def test_nonmapping_sample_between_gives_unknown() -> None:
    """A non-mapping row among good samples forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        "not a mapping",
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_unknown_pressure_level_between_gives_unknown() -> None:
    """A pressure_level not in {1, 2, 4} forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 3, "swap_used_mb": 110},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_true_pressure_level_between_gives_unknown() -> None:
    """A bool pressure_level among good samples forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": True, "swap_used_mb": 110},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_missing_pressure_level_between_gives_unknown() -> None:
    """A sample missing pressure_level forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"swap_used_mb": 110},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_missing_swap_between_gives_unknown() -> None:
    """A sample missing swap_used_mb forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_nonfinite_swap_between_gives_unknown() -> None:
    """A nonfinite swap_used_mb forces unknown."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 1, "swap_used_mb": float("nan")},
        {"pressure_level": 1, "swap_used_mb": 100},
    ]
    assert slot_evidence.memory_signal(samples, _ok_attempts()) == "unknown"


def test_invalid_oom_kills_bad_type_gives_unknown() -> None:
    """A string oom_kills counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": "bad", "exit_137": 0},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_oom_kills_negative_gives_unknown() -> None:
    """A negative oom_kills counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": -1, "exit_137": 0},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_oom_kills_bool_gives_unknown() -> None:
    """A bool oom_kills counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": True, "exit_137": 0},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_oom_kills_float_gives_unknown() -> None:
    """A float oom_kills counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 1.5, "exit_137": 0},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_exit_137_bad_type_gives_unknown() -> None:
    """A string exit_137 counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 0, "exit_137": "bad"},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_exit_137_negative_gives_unknown() -> None:
    """A negative exit_137 counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 0, "exit_137": -1},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_exit_137_bool_gives_unknown() -> None:
    """A bool exit_137 counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 0, "exit_137": True},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_invalid_exit_137_float_gives_unknown() -> None:
    """A float exit_137 counter makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 0, "exit_137": 1.5},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_nonmapping_attempt_gives_unknown() -> None:
    """A non-mapping attempt row makes the attempt invalid."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        "not a mapping",
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "unknown"


def test_positive_kill_supersedes_absent_other_counter() -> None:
    """A positive oom_kills overrides missing exit_137, yielding kill."""
    samples = _ok_samples()
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 1},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "kill"


def test_pressure_supersedes_kill() -> None:
    """A real pressure signal overrides a kill attempt, yielding pressure."""
    samples = [
        {"pressure_level": 1, "swap_used_mb": 100},
        {"pressure_level": 2, "swap_used_mb": 110},
    ]
    attempts = [
        {"oom_kills": 0, "exit_137": 0},
        {"oom_kills": 1},
    ]
    assert slot_evidence.memory_signal(samples, attempts) == "pressure"
