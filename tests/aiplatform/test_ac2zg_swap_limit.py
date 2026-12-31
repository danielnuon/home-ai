"""Tests for memory_signal swap_limit_mb parameter."""

import importlib
import sys
from math import inf, nan
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = importlib.import_module("slot_evidence")


def _make_samples(swap_values: list[int | float]) -> list[dict[str, object]]:
    """Build samples with pressure_level 1 from a list of swap numbers."""
    return [{"pressure_level": 1, "swap_used_mb": s} for s in swap_values]


def _good_attempts() -> list[dict[str, object]]:
    """Return one good attempt record."""
    return [{"oom_kills": 0, "exit_137": 0}]


class TestSwapLimitBasic:
    """Basic swap_limit_mb=256 threshold tests."""

    def test_57_59_ok_with_limit(self) -> None:
        """[57, 59] gives ok with swap_limit_mb=256."""
        samples = _make_samples([57, 59])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "ok"

    def test_57_59_swap_without_limit(self) -> None:
        """The same without the argument gives swap."""
        samples = _make_samples([57, 59])
        assert slot_evidence.memory_signal(samples, _good_attempts()) == "swap"

    def test_0_256_ok(self) -> None:
        """[0, 256] gives ok with swap_limit_mb=256."""
        samples = _make_samples([0, 256])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "ok"

    def test_0_256_5_swap(self) -> None:
        """[0, 256.5] gives swap with swap_limit_mb=256."""
        samples = _make_samples([0, 256.5])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "swap"

    def test_slow_growth(self) -> None:
        """[0, 100, 200, 300] gives swap (slow growth) with swap_limit_mb=256."""
        samples = _make_samples([0, 100, 200, 300])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "swap"

    def test_drop_then_ok(self) -> None:
        """[500, 100, 300] gives ok with swap_limit_mb=256."""
        samples = _make_samples([500, 100, 300])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "ok"

    def test_drop_then_swap(self) -> None:
        """[500, 100, 400] gives swap with swap_limit_mb=256."""
        samples = _make_samples([500, 100, 400])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "swap"

    def test_drop_small(self) -> None:
        """[500, 10] gives ok with swap_limit_mb=256."""
        samples = _make_samples([500, 10])
        assert slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "ok"


class TestSwapLimitOrdering:
    """swap_limit_mb with pressure and kill ordering."""

    def test_pressure_takes_precedence(self) -> None:
        """[0, 300] with pressure_level 2 at the end gives pressure."""
        samples = _make_samples([0, 300])
        samples.append({"pressure_level": 2, "swap_used_mb": 300})
        assert (
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=256) == "pressure"
        )

    def test_kill_takes_precedence(self) -> None:
        """[0, 300] with an oom kill gives kill."""
        samples = _make_samples([0, 300])
        attempts = [{"oom_kills": 1, "exit_137": 0}]
        assert slot_evidence.memory_signal(samples, attempts, swap_limit_mb=256) == "kill"


class TestSwapLimitNoAttempts:
    """swap_limit_mb with no attempts."""

    def test_swap_with_no_attempts(self) -> None:
        """[0, 300] with no attempts gives swap with swap_limit_mb=256."""
        samples = _make_samples([0, 300])
        assert slot_evidence.memory_signal(samples, [], swap_limit_mb=256) == "swap"

    def test_unknown_with_no_attempts_flat(self) -> None:
        """[0, 100] with no attempts gives unknown with swap_limit_mb=256."""
        samples = _make_samples([0, 100])
        assert slot_evidence.memory_signal(samples, [], swap_limit_mb=256) == "unknown"


class TestSwapLimitInvalid:
    """swap_limit_mb validation raises ValueError."""

    def test_bool_true_raises(self) -> None:
        """swap_limit_mb=True raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=True)

    def test_string_raises(self) -> None:
        """swap_limit_mb="256" raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb="256")

    def test_none_raises(self) -> None:
        """swap_limit_mb=None raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=None)

    def test_negative_raises(self) -> None:
        """swap_limit_mb=-1 raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=-1)

    def test_nan_raises(self) -> None:
        """swap_limit_mb=nan raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=nan)

    def test_inf_raises(self) -> None:
        """swap_limit_mb=inf raises ValueError."""
        samples = _make_samples([0, 300])
        with pytest.raises(ValueError):
            slot_evidence.memory_signal(samples, _good_attempts(), swap_limit_mb=inf)

    def test_bool_true_raises_empty_samples(self) -> None:
        """swap_limit_mb=True with empty samples raises ValueError."""
        with pytest.raises(ValueError):
            slot_evidence.memory_signal([], _good_attempts(), swap_limit_mb=True)
