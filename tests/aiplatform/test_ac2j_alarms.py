"""Tests for memory_signal swap detection with gaps and chat_signal thresholds."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = importlib.import_module("slot_evidence")


class TestSwapAroundMalformedRow:
    """Swap is detected across a malformed row."""

    def test_swap_with_malformed_row_in_between(self) -> None:
        """Two valid samples with a malformed row in between returns swap."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": "bad"},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "swap"

    def test_swap_with_no_attempts(self) -> None:
        """Swap is detected with no attempts when samples show a rise."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        assert slot_evidence.memory_signal(samples, []) == "swap"

    def test_no_attempt_flat_returns_unknown(self) -> None:
        """No attempts with flat swap returns unknown."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 10},
        ]
        assert slot_evidence.memory_signal(samples, []) == "unknown"

    def test_swap_rise_across_gap_before_completion(self) -> None:
        """Swap rise across a gap before first completion is detected."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": "bad"},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        assert slot_evidence.memory_signal(samples, []) == "swap"

    def test_pressure_alarm_without_attempts(self) -> None:
        """Pressure alarm is detected without attempts."""
        samples = [
            {"pressure_level": 2, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        assert slot_evidence.memory_signal(samples, []) == "pressure"

    def test_swap_despite_invalid_kill_count(self) -> None:
        """Swap is detected when attempts have invalid oom_kills."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        attempts = [{"oom_kills": -1, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "swap"

    def test_no_rise_with_gap(self) -> None:
        """No rise across valid samples with a gap returns unknown."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": "bad"},
            {"pressure_level": 1, "swap_used_mb": 10},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "unknown"

    def test_change_after_decrease(self) -> None:
        """Swap is detected after a decrease followed by a rise."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 5},
            {"pressure_level": 1, "swap_used_mb": 8},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "swap"


class TestLargeIntComparison:
    """Very large integers are compared directly without float conversion."""

    def test_large_int_then_plus_one(self) -> None:
        """10**400 then 10**400+1 returns swap without float conversion."""
        big = 10**400
        samples = [
            {"pressure_level": 1, "swap_used_mb": big},
            {"pressure_level": 1, "swap_used_mb": big + 1},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "swap"

    def test_large_int_equal_returns_unknown(self) -> None:
        """Two equal large ints with invalid row returns unknown."""
        big = 10**400
        samples = [
            {"pressure_level": 1, "swap_used_mb": big},
            {"pressure_level": 1, "swap_used_mb": "bad"},
            {"pressure_level": 1, "swap_used_mb": big},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "unknown"


class TestPressureAndKill:
    """Pressure and kill alarm precedence tests."""

    def test_pressure_with_valid_samples(self) -> None:
        """Pressure is detected with valid samples and attempts."""
        samples = [
            {"pressure_level": 2, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        attempts = [{"oom_kills": 0, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "pressure"

    def test_kill_takes_precedence_over_swap(self) -> None:
        """Kill alarm takes precedence over swap."""
        samples = [
            {"pressure_level": 1, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        attempts = [{"oom_kills": 1, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "kill"

    def test_pressure_takes_precedence_over_kill(self) -> None:
        """Pressure takes precedence over kill."""
        samples = [
            {"pressure_level": 2, "swap_used_mb": 10},
            {"pressure_level": 1, "swap_used_mb": 11},
        ]
        attempts = [{"oom_kills": 1, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts) == "pressure"


class TestChatSignal:
    """Tests for chat_signal with numeric thresholds."""

    def test_accepts_small_finite_value(self) -> None:
        """A finite value of 1.5 is accepted and returns ok."""
        rows = [{"first_word_ms": 1.5}]
        assert slot_evidence.chat_signal(rows) == "ok"

    def test_accepts_exact_3000(self) -> None:
        """A value of exactly 3000.0 is accepted and returns ok."""
        rows = [{"first_word_ms": 3000.0}]
        assert slot_evidence.chat_signal(rows) == "ok"

    def test_rejects_3000_1_as_slow(self) -> None:
        """A value of 3000.1 is rejected as slow."""
        rows = [{"first_word_ms": 3000.1}]
        assert slot_evidence.chat_signal(rows) == "slow"

    def test_accepts_3000_int(self) -> None:
        """A value of exactly 3000 (int) returns ok."""
        rows = [{"first_word_ms": 3000}]
        assert slot_evidence.chat_signal(rows) == "ok"

    def test_rejects_negative_as_unknown(self) -> None:
        """A negative value returns unknown."""
        rows = [{"first_word_ms": -1}]
        assert slot_evidence.chat_signal(rows) == "unknown"
