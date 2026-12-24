"""Tests for the offline maintenance checks in scan_batch.

Verifies the Check dataclass, checks() factory, and their properties.
"""

import dataclasses

import pytest

from aiplatform.jobs.scan_batch import Check, checks


class TestCheckDataclass:
    """Frozen dataclass Check properties."""

    def test_check_is_frozen(self) -> None:
        """Check instances are immutable."""
        check = Check(name="ruff", argv=("ruff", "check", "."), timeout_s=300)
        with pytest.raises(dataclasses.FrozenInstanceError):
            check.name = "other"

    def test_check_equality(self) -> None:
        """Two Checks with same fields are equal."""
        a = Check(name="ruff", argv=("ruff", "check", "."), timeout_s=300)
        b = Check(name="ruff", argv=("ruff", "check", "."), timeout_s=300)
        assert a == b

    def test_check_hashable(self) -> None:
        """Frozen Check instances are hashable."""
        check = Check(name="ruff", argv=("ruff", "check", "."), timeout_s=300)
        hash(check)


class TestChecksFactory:
    """checks() returns the correct fixed tuple."""

    def test_returns_tuple(self) -> None:
        """checks() returns a tuple."""
        result = checks()
        assert isinstance(result, tuple)

    def test_exact_count(self) -> None:
        """Exactly four checks are returned."""
        result = checks()
        assert len(result) == 4

    def test_exact_names(self) -> None:
        """Names are ruff, mypy, vulture, pytest in order."""
        result = checks()
        names = [c.name for c in result]
        assert names == ["ruff", "mypy", "vulture", "pytest"]

    def test_exact_argv(self) -> None:
        """Each check has the correct argv tuple."""
        result = checks()
        assert result[0].argv == ("ruff", "check", "--output-format", "concise", ".")
        assert result[1].argv == ("mypy",)
        assert result[2].argv == ("vulture",)
        expected_pytest = (
            "python",
            "-m",
            "pytest",
            "-q",
            "tests/aiplatform",
            "tests/control_center",
        )
        assert result[3].argv == expected_pytest

    def test_exact_timeouts(self) -> None:
        """Each check has the correct timeout in seconds."""
        result = checks()
        assert result[0].timeout_s == 300
        assert result[1].timeout_s == 600
        assert result[2].timeout_s == 300
        assert result[3].timeout_s == 1200

    def test_all_timeouts_positive(self) -> None:
        """All timeouts are positive integers."""
        for check in checks():
            assert isinstance(check.timeout_s, int)
            assert check.timeout_s > 0

    def test_frozen_instances(self) -> None:
        """All returned checks are frozen (immutable)."""
        for check in checks():
            with pytest.raises(dataclasses.FrozenInstanceError):
                check.name = "other"

    def test_independence(self) -> None:
        """Multiple calls return independent tuples."""
        a = checks()
        b = checks()
        assert a is not b
        assert a[0] is not b[0]

    def test_no_execution_side_effects(self) -> None:
        """Calling checks() does not execute any commands."""
        import subprocess

        original = subprocess.run
        executed = []

        def mock_run(*args, **kwargs):
            executed.append(True)
            return original(*args, **kwargs)

        subprocess.run = mock_run
        try:
            checks()
            assert len(executed) == 0, "checks() must not execute any commands"
        finally:
            subprocess.run = original
