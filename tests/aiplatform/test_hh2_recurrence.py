"""Tests for heal_history.repeated (spec hh2-recurrence)."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

heal_history = importlib.import_module("heal_history")


def _utc(year: int, month: int, day: int, hour: int = 0) -> datetime:
    """Return an aware UTC datetime."""
    return datetime(year, month, day, hour, tzinfo=UTC)


class TestRepeatedBasic:
    """Tests for the repeated function."""

    def test_exact_boundary_zero(self) -> None:
        """failed_at == closed_at returns True for matching signature."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, closed) is True

    def test_exact_boundary_seven_days(self) -> None:
        """failed_at exactly 7 days after closed_at returns True."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        failed = _utc(2026, 1, 8)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is True

    def test_one_second_later(self) -> None:
        """failed_at 7 days + 1 second after closed_at returns False."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        failed = _utc(2026, 1, 8) + timedelta(seconds=1)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is False

    def test_one_second_before_boundary(self) -> None:
        """failed_at 7 days - 1 second after closed_at returns True."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        failed = _utc(2026, 1, 8) - timedelta(seconds=1)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is True

    def test_future_closure(self) -> None:
        """closed_at after failed_at (negative delta) returns False."""
        sig = "sig-a"
        closed = _utc(2026, 1, 10)
        failed = _utc(2026, 1, 1)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is False

    def test_repeat_same_instant(self) -> None:
        """Two identical (sig, closed_at) entries still returns True."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        history: list[tuple[str, datetime]] = [(sig, closed), (sig, closed)]
        assert heal_history.repeated(history, sig, closed) is True

    def test_unrelated_signatures(self) -> None:
        """Different signature returns False."""
        history: list[tuple[str, datetime]] = [("sig-b", _utc(2026, 1, 1))]
        assert heal_history.repeated(history, "sig-a", _utc(2026, 1, 2)) is False

    def test_naive_timestamp_in_iterator_after_match(self) -> None:
        """A naive closed_at after a match raises ValueError."""
        sig = "sig-a"
        closed_aware = _utc(2026, 1, 1)
        closed_naive = datetime(2026, 1, 2)  # naive
        history: list[tuple[str, datetime]] = [(sig, closed_aware), ("sig-b", closed_naive)]
        with pytest.raises(ValueError, match="closed_at must be an aware datetime"):
            heal_history.repeated(history, "sig-b", _utc(2026, 1, 3))

    def test_naive_failed_at_raises(self) -> None:
        """A naive failed_at raises ValueError."""
        with pytest.raises(ValueError, match="failed_at must be an aware datetime"):
            heal_history.repeated([], "sig-a", datetime(2026, 1, 1))

    def test_blank_signature_raises(self) -> None:
        """A blank current signature raises ValueError."""
        with pytest.raises(ValueError, match="Blank signature is not allowed"):
            heal_history.repeated([], "", _utc(2026, 1, 1))

    def test_empty_history(self) -> None:
        """Empty history returns False."""
        assert heal_history.repeated([], "sig-a", _utc(2026, 1, 1)) is False

    def test_different_timezones(self) -> None:
        """Different UTC offsets both work as aware datetimes."""
        from zoneinfo import ZoneInfo

        est = ZoneInfo("America/New_York")
        sig = "sig-a"
        closed = datetime(2026, 1, 1, tzinfo=est)
        failed = datetime(2026, 1, 8, tzinfo=est)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is True

    def test_iterator_input(self) -> None:
        """An iterator (not just a list) works correctly."""
        sig = "sig-a"
        closed = _utc(2026, 1, 1)
        history = iter([(sig, closed)])
        assert heal_history.repeated(history, sig, closed) is True

    def test_fall_back_one_extra_hour(self) -> None:
        """2026-10-31 noon and 2026-11-07 noon LA must be False (7d+1h)."""
        from zoneinfo import ZoneInfo

        la = ZoneInfo("America/Los_Angeles")
        sig = "sig-a"
        closed = datetime(2026, 10, 31, 12, 0, tzinfo=la)
        failed = datetime(2026, 11, 7, 12, 0, tzinfo=la)
        history: list[tuple[str, datetime]] = [(sig, closed)]
        assert heal_history.repeated(history, sig, failed) is False

    def test_space_only_signature_raises(self) -> None:
        """A whitespace-only current signature raises ValueError."""
        with pytest.raises(ValueError, match="Blank signature is not allowed"):
            heal_history.repeated([], "   ", _utc(2026, 1, 1))
