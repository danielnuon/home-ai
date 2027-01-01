"""Weekly numbers: wall_s rejection for bad types and values (wn4k)."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

END = datetime(2026, 1, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def attempt(ago: timedelta, wall_s: Any = 120, **more: Any) -> dict[str, Any]:
    """One attempt row."""
    return {
        "time": (END - ago).isoformat(),
        "result": "review",
        "wall_s": wall_s,
        "persona": "coder",
        "tokens_in": 10,
        "tokens_out": 5,
        **more,
    }


class TestSecondsBadTypes:
    """_seconds rejects bool, non-numeric, negative, nonfinite and over-2**63-1."""

    @pytest.mark.parametrize(
        "value",
        [True, False, "120", None, [1], {"a": 1}, b"120", object(), 1 + 2j],
    )
    def test_rejects_bad_types(self, value: object) -> None:
        """Non-numeric and bool values are rejected."""
        assert weekly_numbers._seconds(value) is False

    def test_rejects_negative(self) -> None:
        """Negative values are rejected."""
        assert weekly_numbers._seconds(-1) is False
        assert weekly_numbers._seconds(-0.001) is False

    def test_rejects_nan(self) -> None:
        """NaN is rejected."""
        assert weekly_numbers._seconds(float("nan")) is False

    def test_rejects_inf(self) -> None:
        """Infinity is rejected."""
        assert weekly_numbers._seconds(float("inf")) is False
        assert weekly_numbers._seconds(float("-inf")) is False

    def test_rejects_above_max(self) -> None:
        """Values above 2**63-1 are rejected."""
        assert weekly_numbers._seconds(2**63) is False
        assert weekly_numbers._seconds(10**999) is False

    def test_rejects_float_above_max(self) -> None:
        """1e308 is rejected."""
        assert weekly_numbers._seconds(1e308) is False

    def test_accepts_zero(self) -> None:
        """Zero is accepted."""
        assert weekly_numbers._seconds(0) is True

    def test_accepts_boundary(self) -> None:
        """2**63-1 is accepted."""
        assert weekly_numbers._seconds(2**63 - 1) is True

    def test_accepts_small(self) -> None:
        """Small positive values are accepted."""
        assert weekly_numbers._seconds(1) is True
        assert weekly_numbers._seconds(0.5) is True


class TestNumbersInvalidWallS:
    """numbers skips invalid wall_s in both weeks without dropping results."""

    def test_bool_wall_s_is_skipped(self) -> None:
        """Bool wall_s is skipped; valid attempts still count."""
        row = attempt(DAY, wall_s=True)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_string_wall_s_is_skipped(self) -> None:
        """String wall_s is skipped; valid attempts still count."""
        row = attempt(DAY, wall_s="120")
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_negative_wall_s_is_skipped(self) -> None:
        """Negative wall_s is skipped."""
        row = attempt(DAY, wall_s=-5)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_nan_wall_s_is_skipped(self) -> None:
        """NaN wall_s is skipped."""
        row = attempt(DAY, wall_s=float("nan"))
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_inf_wall_s_is_skipped(self) -> None:
        """Infinity wall_s is skipped."""
        row = attempt(DAY, wall_s=float("inf"))
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_above_max_wall_s_is_skipped(self) -> None:
        """Values above 2**63-1 are skipped."""
        row = attempt(DAY, wall_s=2**63)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_10_to_999_is_skipped(self) -> None:
        """10**999 is skipped."""
        row = attempt(DAY, wall_s=10**999)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_1e308_is_skipped(self) -> None:
        """1e308 is skipped."""
        row = attempt(DAY, wall_s=1e308)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1

    def test_10_to_999_twice_in_one_week(self) -> None:
        """10**999 twice alongside a valid attempt counts the valid one."""
        rows = [
            attempt(DAY * 2, wall_s=10**999),
            attempt(DAY, wall_s=10**999),
            attempt(DAY / 2, wall_s=60),
        ]
        figures = weekly_numbers.numbers(rows, [], [], END)
        assert figures["wall"]["samples"] == 1
        assert figures["totals"]["skipped"] == 2
        assert figures["totals"]["wall_s"] == 60.0

    def test_1e308_twice_in_one_week(self) -> None:
        """1e308 twice alongside a valid attempt counts the valid one."""
        rows = [
            attempt(DAY * 2, wall_s=1e308),
            attempt(DAY, wall_s=1e308),
            attempt(DAY / 2, wall_s=60),
        ]
        figures = weekly_numbers.numbers(rows, [], [], END)
        assert figures["wall"]["samples"] == 1
        assert figures["totals"]["skipped"] == 2
        assert figures["totals"]["wall_s"] == 60.0

    def test_both_weeks_skip_invalid(self) -> None:
        """Invalid wall_s is skipped in both the current and previous week."""
        before_row = attempt(DAY * 10, wall_s=True)
        week_row = attempt(DAY, wall_s="bad")
        figures = weekly_numbers.numbers([before_row, week_row], [], [], END)
        assert figures["wall"] is None
        assert figures["totals"]["skipped"] == 1
        assert figures["totals_before"]["skipped"] == 1

    def test_boundary_value_accepted(self) -> None:
        """2**63-1 is accepted as a valid wall_s."""
        row = attempt(DAY, wall_s=2**63 - 1)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"]["samples"] == 1
        assert figures["totals"]["wall_s"] == float(2**63 - 1)

    def test_zero_accepted(self) -> None:
        """Zero wall_s is accepted."""
        row = attempt(DAY, wall_s=0)
        figures = weekly_numbers.numbers([row], [], [], END)
        assert figures["wall"]["samples"] == 1
        assert figures["totals"]["wall_s"] == 0.0


class TestUnchangedInputs:
    """Original input rows and tuning.compare_windows inputs are unchanged."""

    def test_original_attempt_unchanged(self) -> None:
        """The original row dict is not mutated."""
        row = attempt(DAY, wall_s=True)
        original_wall = row["wall_s"]
        weekly_numbers.numbers([row], [], [], END)
        assert row["wall_s"] is original_wall

    def test_original_before_unchanged(self) -> None:
        """Rows in the previous week are not mutated."""
        row = attempt(DAY * 10, wall_s=10**999)
        original_wall = row["wall_s"]
        weekly_numbers.numbers([row], [], [], END)
        assert row["wall_s"] is original_wall

    def test_personas_get_original_rows(self) -> None:
        """tuning.compare_windows receives original rows, not cleaned copies."""
        row = attempt(DAY, wall_s=True)
        before_row = attempt(DAY * 10, wall_s=10**999)
        figures = weekly_numbers.numbers([before_row, row], [], [], END)
        # personas should still have the original wall_s values
        for persona in figures["personas"]:
            assert persona["before_attempts"] == 1
            assert persona["after_attempts"] == 1


class TestJsonSerialization:
    """Figures serialize to JSON with allow_nan=False."""

    def test_bad_wall_s_serializes(self) -> None:
        """Figures with skipped wall_s values serialize cleanly."""
        row = attempt(DAY, wall_s=10**999)
        figures = weekly_numbers.numbers([row], [], [], END)
        json.dumps(figures, allow_nan=False)

    def test_mixed_serializes(self) -> None:
        """Figures with both valid and invalid wall_s serialize cleanly."""
        rows = [
            attempt(DAY * 2, wall_s=1e308),
            attempt(DAY, wall_s=60),
        ]
        figures = weekly_numbers.numbers(rows, [], [], END)
        json.dumps(figures, allow_nan=False)

    def test_both_weeks_serializes(self) -> None:
        """Figures with invalid wall_s in both weeks serialize cleanly."""
        rows = [
            attempt(DAY * 10, wall_s=True),
            attempt(DAY * 5, wall_s="nope"),
            attempt(DAY, wall_s=10**999),
            attempt(DAY / 2, wall_s=30),
        ]
        figures = weekly_numbers.numbers(rows, [], [], END)
        json.dumps(figures, allow_nan=False)
