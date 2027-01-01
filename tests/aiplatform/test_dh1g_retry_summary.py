"""Tests for repair_feedback.retry_summary."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

import importlib

repair_feedback = importlib.import_module("repair_feedback")


def _expected(steps: int | None, touched: int | None, checks_started: bool) -> str:
    steps_str = str(steps) if steps is not None else "unknown"
    touched_str = str(touched) if touched is not None else "unknown"
    checks_line = "Checks started. Run them again." if checks_started else "Checks did not start."
    return (
        f"Previous step limit. Steps used: {steps_str}. Files touched: {touched_str}.\n"
        f"{checks_line}\n"
        "Inspect the current files. Finish the Do list and run every check before submitting."
    )


class TestRetrySummaryValid:
    """Valid input combinations produce the expected three-line output."""

    def test_zero_steps_zero_touched_checks_false(self) -> None:
        """Zero steps and touched with checks not started."""
        result = repair_feedback.retry_summary(0, 0, checks_started=False)
        assert result == _expected(0, 0, False)
        assert result.count("\n") == 2

    def test_zero_steps_zero_touched_checks_true(self) -> None:
        """Zero steps and touched with checks started."""
        result = repair_feedback.retry_summary(0, 0, checks_started=True)
        assert result == _expected(0, 0, True)
        assert result.count("\n") == 2

    def test_one_step_one_touched_checks_false(self) -> None:
        """One step and one file touched with checks not started."""
        result = repair_feedback.retry_summary(1, 1, checks_started=False)
        assert result == _expected(1, 1, False)

    def test_one_step_one_touched_checks_true(self) -> None:
        """One step and one file touched with checks started."""
        result = repair_feedback.retry_summary(1, 1, checks_started=True)
        assert result == _expected(1, 1, True)

    def test_both_none_checks_false(self) -> None:
        """Both steps and touched are None with checks not started."""
        result = repair_feedback.retry_summary(None, None, checks_started=False)
        assert result == _expected(None, None, False)
        assert "unknown" in result

    def test_both_none_checks_true(self) -> None:
        """Both steps and touched are None with checks started."""
        result = repair_feedback.retry_summary(None, None, checks_started=True)
        assert result == _expected(None, None, True)
        assert "unknown" in result

    def test_mixed_none_and_values_checks_false(self) -> None:
        """Steps is a value, touched is None with checks not started."""
        result = repair_feedback.retry_summary(42, None, checks_started=False)
        assert result == _expected(42, None, False)

    def test_mixed_values_and_none_checks_true(self) -> None:
        """Steps is None, touched is a value with checks started."""
        result = repair_feedback.retry_summary(None, 7, checks_started=True)
        assert result == _expected(None, 7, True)

    def test_max_valid_steps(self) -> None:
        """Maximum valid value 1_000_000 for both steps and touched."""
        result = repair_feedback.retry_summary(1_000_000, 1_000_000, checks_started=False)
        assert result == _expected(1_000_000, 1_000_000, False)

    def test_max_valid_steps_with_true_checks(self) -> None:
        """Maximum valid value 1_000_000 with checks started."""
        result = repair_feedback.retry_summary(1_000_000, 1_000_000, checks_started=True)
        assert result == _expected(1_000_000, 1_000_000, True)


class TestRetrySummaryInvalid:
    """Invalid inputs raise ValueError with the correct message."""

    def test_bool_steps(self) -> None:
        """Boolean steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(True, 0, checks_started=False)

    def test_bool_touched(self) -> None:
        """Boolean touched should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, False, checks_started=False)

    def test_bool_checks_started(self) -> None:
        """Non-bool checks_started should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, 0, checks_started=1)

    def test_float_steps(self) -> None:
        """Float steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(1.5, 0, checks_started=False)

    def test_float_touched(self) -> None:
        """Float touched should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, 2.5, checks_started=False)

    def test_negative_steps(self) -> None:
        """Negative steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(-1, 0, checks_started=False)

    def test_negative_touched(self) -> None:
        """Negative touched should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, -1, checks_started=False)

    def test_too_large_steps(self) -> None:
        """Steps above 1_000_000 should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(1_000_001, 0, checks_started=False)

    def test_too_large_touched(self) -> None:
        """Touched above 1_000_000 should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, 1_000_001, checks_started=False)

    def test_string_steps(self) -> None:
        """String steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary("100", 0, checks_started=False)

    def test_string_touched(self) -> None:
        """String touched should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, "5", checks_started=False)

    def test_string_checks_started(self) -> None:
        """String checks_started should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(0, 0, checks_started="yes")

    def test_none_steps_with_nonbool_checks(self) -> None:
        """Int checks_started with None steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(None, None, checks_started=0)

    def test_inject_marker_in_string(self) -> None:
        """String injection attempt in steps should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary("Previous step limit", 0, checks_started=False)

    def test_no_leaked_text_on_error(self) -> None:
        """Error for too-large steps should not leak text."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(1_000_001, 0, checks_started=False)

    def test_none_steps_none_touched_with_int_checks(self) -> None:
        """Int checks_started with None steps and touched should raise ValueError."""
        with pytest.raises(ValueError, match="invalid retry summary"):
            repair_feedback.retry_summary(None, None, checks_started=1)


class TestRetrySummaryOutputFormat:
    """Output format is exactly three lines with no trailing newline."""

    def test_no_trailing_newline(self) -> None:
        """Result should not end with a newline."""
        result = repair_feedback.retry_summary(0, 0, checks_started=False)
        assert not result.endswith("\n")

    def test_exactly_three_lines(self) -> None:
        """Result should have exactly three lines."""
        result = repair_feedback.retry_summary(0, 0, checks_started=False)
        lines = result.split("\n")
        assert len(lines) == 3

    def test_line_1_format(self) -> None:
        """First line matches the expected format with values."""
        result = repair_feedback.retry_summary(5, 3, checks_started=False)
        assert result.startswith("Previous step limit. Steps used: 5. Files touched: 3.")

    def test_line_2_checks_started_true(self) -> None:
        """Second line when checks started is True."""
        result = repair_feedback.retry_summary(0, 0, checks_started=True)
        assert "Checks started. Run them again." in result

    def test_line_2_checks_started_false(self) -> None:
        """Second line when checks started is False."""
        result = repair_feedback.retry_summary(0, 0, checks_started=False)
        assert "Checks did not start." in result

    def test_line_3_is_constant(self) -> None:
        """Third line is always the same message."""
        result = repair_feedback.retry_summary(0, 0, checks_started=False)
        assert result.endswith(
            "Inspect the current files. Finish the Do list and run every check before submitting."
        )
