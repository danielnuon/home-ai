"""Tests for mini_usage.cpu_percent (spec hw1a-cpu-share)."""

from __future__ import annotations

import pytest

from aiplatform.operations.mini_usage import Ticks, cpu_percent


class TestBasic:
    """Basic CPU percent calculations."""

    def test_full_utilization(self) -> None:
        """All busy counters increase equally, idle stays same."""
        prev: Ticks = (100, 100, 500, 100)
        cur: Ticks = (200, 200, 500, 200)
        assert cpu_percent(prev, cur) == 100.0

    def test_zero_utilization(self) -> None:
        """Only idle changes; busy counters unchanged."""
        prev: Ticks = (100, 100, 500, 100)
        cur: Ticks = (100, 100, 600, 100)
        assert cpu_percent(prev, cur) == 0.0

    def test_nice_only_100(self) -> None:
        """Only nice changes; 100% busy."""
        prev: Ticks = (100, 100, 500, 0)
        cur: Ticks = (100, 100, 500, 100)
        assert cpu_percent(prev, cur) == 100.0

    def test_half_busy(self) -> None:
        """User and system increase equally, idle stays same."""
        prev: Ticks = (0, 0, 1000, 0)
        cur: Ticks = (100, 100, 1000, 0)
        assert cpu_percent(prev, cur) == 100.0

    def test_nonzero_baseline(self) -> None:
        """Computing deltas from nonzero baselines."""
        prev: Ticks = (1000, 500, 2000, 100)
        cur: Ticks = (1100, 600, 2000, 150)
        # busy delta = (100 + 100 + 50) = 250, total delta = 250
        assert cpu_percent(prev, cur) == 100.0

    def test_all_four_changing(self) -> None:
        """All four terms change equally."""
        prev: Ticks = (100, 200, 300, 400)
        cur: Ticks = (200, 300, 400, 500)
        # busy = (100 + 100 + 100) = 300, total = 400
        assert cpu_percent(prev, cur) == 75.0

    def test_one_third_rounding(self) -> None:
        """1/3 rounds to 33.3."""
        prev: Ticks = (0, 0, 0, 0)
        cur: Ticks = (1, 0, 2, 0)
        # busy = 1, total = 3
        assert cpu_percent(prev, cur) == 33.3


class TestMissingAndZero:
    """Edge cases for missing samples and zero deltas."""

    def test_previous_none(self) -> None:
        """Missing previous sample returns None."""
        assert cpu_percent(None, (1, 2, 3, 4)) is None

    def test_current_none(self) -> None:
        """Missing current sample returns None."""
        assert cpu_percent((1, 2, 3, 4), None) is None

    def test_both_none(self) -> None:
        """Both samples missing returns None."""
        assert cpu_percent(None, None) is None

    def test_zero_delta(self) -> None:
        """No elapsed ticks returns None."""
        prev: Ticks = (100, 200, 300, 400)
        cur: Ticks = (100, 200, 300, 400)
        assert cpu_percent(prev, cur) is None


class TestValidation:
    """Validation of tick inputs."""

    def test_wrong_length(self) -> None:
        """Tuple with wrong number of elements raises ValueError."""
        with pytest.raises(ValueError):
            cpu_percent((1, 2, 3), (1, 2, 3, 4))

    def test_wrong_length_current(self) -> None:
        """Current with wrong number of elements raises ValueError."""
        with pytest.raises(ValueError):
            cpu_percent((1, 2, 3, 4), (1, 2, 3))

    def test_bool_rejected(self) -> None:
        """Bool values are rejected (bool is subclass of int)."""
        with pytest.raises(TypeError):
            cpu_percent((True, 2, 3, 4), (1, 2, 3, 4))

    def test_bool_rejected_current(self) -> None:
        """Bool in current sample raises TypeError."""
        with pytest.raises(TypeError):
            cpu_percent((1, 2, 3, 4), (1, True, 3, 4))

    def test_negative_counter(self) -> None:
        """Negative counter raises ValueError."""
        with pytest.raises(ValueError):
            cpu_percent((-1, 2, 3, 4), (1, 2, 3, 4))

    def test_overflow_counter(self) -> None:
        """Counter > 2^32-1 raises ValueError."""
        with pytest.raises(ValueError):
            cpu_percent((0, 0, 0, 4_294_967_296), (1, 2, 3, 4))

    def test_bound_max(self) -> None:
        """Max valid 32-bit value is accepted."""
        val = 4_294_967_295
        prev: Ticks = (0, 0, 0, 0)
        cur: Ticks = (val, val, val, val)
        # all four counters increase equally: busy=3/4 total=4/4 -> 75%
        assert cpu_percent(prev, cur) == 75.0

    def test_bound_zero(self) -> None:
        """Zero is a valid counter value."""
        prev: Ticks = (0, 0, 0, 0)
        cur: Ticks = (1, 2, 3, 4)
        # busy = 1+2+4=7, total = 1+2+3+4=10 -> 70%
        assert cpu_percent(prev, cur) == 70.0

    def test_list_rejected(self) -> None:
        """Lists are rejected (must be tuple)."""
        with pytest.raises(TypeError):
            cpu_percent([1, 2, 3, 4], (1, 2, 3, 4))

    def test_reset_detected(self) -> None:
        """Backwards counter (reset/wrap) raises ValueError."""
        prev: Ticks = (100, 200, 300, 400)
        cur: Ticks = (50, 200, 300, 400)
        with pytest.raises(ValueError):
            cpu_percent(prev, cur)

    def test_reset_in_nice(self) -> None:
        """Backwards in nice counter raises ValueError."""
        prev: Ticks = (100, 200, 300, 400)
        cur: Ticks = (200, 300, 400, 100)
        with pytest.raises(ValueError):
            cpu_percent(prev, cur)

    def test_float_rejected(self) -> None:
        """Float values are rejected."""
        with pytest.raises(TypeError):
            cpu_percent((1.0, 2, 3, 4), (1, 2, 3, 4))

    def test_string_rejected(self) -> None:
        """String values are rejected."""
        with pytest.raises(TypeError):
            cpu_percent(("1", "2", "3", "4"), (1, 2, 3, 4))
