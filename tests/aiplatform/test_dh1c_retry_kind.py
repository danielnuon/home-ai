"""Tests for repair_causes.failure_cause offline."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
repair_causes = importlib.import_module("repair_causes")


class TestInfraPrecedence:
    """infrastructure True always returns 'infra' regardless of other flags."""

    def test_infra_overrides_overflow(self) -> None:
        """Infrastructure True takes precedence over ContextWindowExceeded."""
        assert (
            repair_causes.failure_cause(
                "ContextWindowExceeded",
                infrastructure=True,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            == "infra"
        )

    def test_infra_overrides_outside_paths(self) -> None:
        """Infrastructure True takes precedence over outside_paths True."""
        assert (
            repair_causes.failure_cause(
                "ok",
                infrastructure=True,
                outside_paths=True,
                changed=True,
                passed=True,
            )
            == "infra"
        )

    def test_infra_overrides_steps(self) -> None:
        """Infrastructure True takes precedence over LimitsExceeded no change."""
        assert (
            repair_causes.failure_cause(
                "LimitsExceeded",
                infrastructure=True,
                outside_paths=False,
                changed=False,
                passed=True,
            )
            == "infra"
        )


class TestOverflow:
    """ContextWindowExceeded and ContextLengthExceeded return 'overflow'."""

    def test_context_window_exceeded(self) -> None:
        """ContextWindowExceeded returns 'overflow'."""
        assert (
            repair_causes.failure_cause(
                "ContextWindowExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            == "overflow"
        )

    def test_context_length_exceeded(self) -> None:
        """ContextLengthExceeded returns 'overflow'."""
        assert (
            repair_causes.failure_cause(
                "ContextLengthExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            == "overflow"
        )

    def test_overflow_not_outside_paths(self) -> None:
        """overflow takes precedence over outside_paths."""
        assert (
            repair_causes.failure_cause(
                "ContextWindowExceeded",
                infrastructure=False,
                outside_paths=True,
                changed=True,
                passed=True,
            )
            == "overflow"
        )


class TestOutsidePaths:
    """outside_paths True returns 'outside_paths'."""

    def test_outside_paths(self) -> None:
        """outside_paths True returns 'outside_paths'."""
        assert (
            repair_causes.failure_cause(
                "ok",
                infrastructure=False,
                outside_paths=True,
                changed=True,
                passed=True,
            )
            == "outside_paths"
        )

    def test_outside_paths_no_exit_status(self) -> None:
        """outside_paths works with any exit_status."""
        assert (
            repair_causes.failure_cause(
                "",
                infrastructure=False,
                outside_paths=True,
                changed=True,
                passed=True,
            )
            == "outside_paths"
        )


class TestSteps:
    """LimitsExceeded with no change returns 'steps'."""

    def test_limits_exceeded_no_change(self) -> None:
        """LimitsExceeded with changed=False returns 'steps'."""
        assert (
            repair_causes.failure_cause(
                "LimitsExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=False,
                passed=True,
            )
            == "steps"
        )

    def test_limits_exceeded_with_change(self) -> None:
        """LimitsExceeded with changed=True falls through."""
        assert (
            repair_causes.failure_cause(
                "LimitsExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=False,
            )
            == "check_failed"
        )


class TestNoChange:
    """No change with no special conditions returns 'no_change'."""

    def test_no_change_default(self) -> None:
        """Default no-change returns 'no_change'."""
        assert (
            repair_causes.failure_cause(
                "ok",
                infrastructure=False,
                outside_paths=False,
                changed=False,
                passed=True,
            )
            == "no_change"
        )

    def test_no_change_empty_exit(self) -> None:
        """Empty exit_status with no change returns 'no_change'."""
        assert (
            repair_causes.failure_cause(
                "",
                infrastructure=False,
                outside_paths=False,
                changed=False,
                passed=True,
            )
            == "no_change"
        )


class TestCheckFailed:
    """Changed and not passed returns 'check_failed'."""

    def test_changed_not_passed(self) -> None:
        """Changed=True and passed=False returns 'check_failed'."""
        assert (
            repair_causes.failure_cause(
                "ok",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=False,
            )
            == "check_failed"
        )

    def test_limits_exceeded_changed_not_passed(self) -> None:
        """LimitsExceeded with changed=True and passed=False returns 'check_failed'."""
        assert (
            repair_causes.failure_cause(
                "LimitsExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=False,
            )
            == "check_failed"
        )


class TestPartialPatch:
    """Changed and passed returns None (partial patch goes to human review)."""

    def test_changed_passed_none(self) -> None:
        """Changed=True and passed=True returns None."""
        assert (
            repair_causes.failure_cause(
                "ok",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            is None
        )

    def test_limits_exceeded_partial_patch(self) -> None:
        """LimitsExceeded with changed=True and passed=True returns None."""
        assert (
            repair_causes.failure_cause(
                "LimitsExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            is None
        )

    def test_overflow_no_partial_patch(self) -> None:
        """Overflow takes precedence, always returns overflow."""
        assert (
            repair_causes.failure_cause(
                "ContextWindowExceeded",
                infrastructure=False,
                outside_paths=False,
                changed=True,
                passed=True,
            )
            == "overflow"
        )


class TestValidation:
    """Input validation raises ValueError for invalid types."""

    def test_non_string_exit_status(self) -> None:
        """Non-string exit_status raises ValueError."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                123, infrastructure=False, outside_paths=False, changed=False, passed=False
            )

    def test_non_bool_infrastructure(self) -> None:
        """Non-bool infrastructure raises ValueError."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                "ok", infrastructure=1, outside_paths=False, changed=False, passed=False
            )

    def test_non_bool_outside_paths(self) -> None:
        """Non-bool outside_paths raises ValueError."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                "ok", infrastructure=False, outside_paths="yes", changed=False, passed=False
            )

    def test_non_bool_changed(self) -> None:
        """Non-bool changed raises ValueError."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                "ok", infrastructure=False, outside_paths=False, changed=1, passed=False
            )

    def test_non_bool_passed(self) -> None:
        """Non-bool passed raises ValueError."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                "ok", infrastructure=False, outside_paths=False, changed=False, passed="true"
            )

    def test_bool_true_not_truthy(self) -> None:
        """True is accepted as bool but 1 is not."""
        with pytest.raises(ValueError, match="invalid failure facts"):
            repair_causes.failure_cause(
                "ok", infrastructure=True, outside_paths=False, changed=1, passed=False
            )
