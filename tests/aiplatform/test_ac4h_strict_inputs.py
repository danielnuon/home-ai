"""Regression tests for slot_summary strict input handling.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta, timezone
from enum import IntEnum
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_summary = importlib.import_module("slot_summary")


class MyInt(IntEnum):
    """A small IntEnum for testing."""

    FOUR = 4


UTC_TZ = UTC
EASTERN = timezone(timedelta(hours=-5))
PST = timezone(timedelta(hours=-8))
STABLE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC_TZ)
START = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
END = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)


def _attempt_row(
    id: str = "t1",
    result: str = "review",
    attempt: int = 1,
    time: str = "2026-01-01T01:00:00+00:00",
    tokens_out: int = 100,
    decode_ms: int = 1000,
    max_streams: int = 1,
) -> dict[str, object]:
    """Build a minimal attempt row."""
    return {
        "id": id,
        "job": "code",
        "lane": "local",
        "result": result,
        "attempt": attempt,
        "time": time,
        "tokens_out": tokens_out,
        "decode_ms": decode_ms,
        "max_streams": max_streams,
    }


def _sample_row(running: int, time: str = "2026-01-01T01:00:00+00:00") -> dict[str, object]:
    """Build a minimal occupancy sample row."""
    return {"time": time, "running": running}


def _chat_row(first_word_ms: int, time: str = "2026-01-01T01:00:00+00:00") -> dict[str, object]:
    """Build a minimal chat measurement row."""
    return {"time": time, "first_word_ms": first_word_ms}


RISKS = {"t1": "R0", "t2": "R1", "t3": "R2"}


class TestRejectIntEnumMember:
    """Reject IntEnum members even when value is valid."""

    def test_intenum_member_rejected(self) -> None:
        """IntEnum member with value 4 is rejected."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=MyInt.FOUR,
                start=START,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )


class TestNaiveClock:
    """Reject naive datetime inputs."""

    def test_naive_start_rejected(self) -> None:
        """Naive start datetime raises ValueError."""
        naive_start = datetime(2026, 1, 1, 1, 0, 0)
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=naive_start,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_naive_end_rejected(self) -> None:
        """Naive end datetime raises ValueError."""
        naive_end = datetime(2026, 1, 1, 2, 0, 0)
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=START,
                end=naive_end,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_naive_stable_since_rejected(self) -> None:
        """Naive stable_since datetime raises ValueError."""
        naive_stable = datetime(2026, 1, 1, 0, 0, 0)
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=START,
                end=END,
                stable_since=naive_stable,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )


class TestNonDatetimeClock:
    """Reject non-datetime inputs."""

    def test_string_clock_rejected(self) -> None:
        """String input for start raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start="2026-01-01T01:00:00+00:00",
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_none_clock_rejected(self) -> None:
        """None input for start raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=None,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )


class TestAwareUTCUnderflow:
    """Test aware datetime that underflows UTC."""

    def test_utc_underflow_raises(self) -> None:
        """Aware datetime that underflows UTC raises ValueError."""
        underflow_tz = timezone(timedelta(hours=5))
        start_underflow = datetime(1, 1, 1, 0, 0, 0, tzinfo=underflow_tz)
        end_underflow = datetime(1, 1, 1, 1, 0, 0, tzinfo=underflow_tz)
        stable_underflow = datetime(1, 1, 1, 0, 0, 0, tzinfo=underflow_tz)
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=start_underflow,
                end=end_underflow,
                stable_since=stable_underflow,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )


class TestValidCount4WithOffsets:
    """Test valid count 4 with inputs at different UTC offsets."""

    def test_different_offsets_same_instant(self) -> None:
        """Same instant at different offsets yields same UTC start/end."""
        start_eastern = datetime(2026, 1, 1, 1, 0, 0, tzinfo=EASTERN)
        end_eastern = datetime(2026, 1, 1, 2, 0, 0, tzinfo=EASTERN)
        stable_eastern = datetime(2026, 1, 1, 0, 0, 0, tzinfo=EASTERN)

        result = slot_summary.summarize(
            n=4,
            start=start_eastern,
            end=end_eastern,
            stable_since=stable_eastern,
            attempts=[],
            samples=[],
            chats=[],
            risks={},
        )

        assert result.n == 4
        assert result.start == datetime(2026, 1, 1, 6, 0, 0, tzinfo=UTC)
        assert result.end == datetime(2026, 1, 1, 7, 0, 0, tzinfo=UTC)

    def test_pst_offsets_same_instant(self) -> None:
        """Same instant at PST offset yields same UTC start/end."""
        start_pst = datetime(2026, 1, 1, 1, 0, 0, tzinfo=PST)
        end_pst = datetime(2026, 1, 1, 2, 0, 0, tzinfo=PST)
        stable_pst = datetime(2026, 1, 1, 0, 0, 0, tzinfo=PST)

        result = slot_summary.summarize(
            n=4,
            start=start_pst,
            end=end_pst,
            stable_since=stable_pst,
            attempts=[],
            samples=[],
            chats=[],
            risks={},
        )

        assert result.n == 4
        assert result.start == datetime(2026, 1, 1, 9, 0, 0, tzinfo=UTC)
        assert result.end == datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)

    def test_utc_input_yields_utc_start_end(self) -> None:
        """UTC inputs yield UTC start/end."""
        result = slot_summary.summarize(
            n=4,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=[],
            samples=[],
            chats=[],
            risks={},
        )

        assert result.n == 4
        assert result.start == datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC)
        assert result.end == datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC)


class TestEmptyIterables:
    """Test with empty iterables and empty risk dict."""

    def test_empty_attempts_samples_chats(self) -> None:
        """Empty iterables produce a valid summary."""
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=[],
            samples=[],
            chats=[],
            risks={},
        )

        assert result.n == 1
        assert result.comparable is False

    def test_empty_risk_dict(self) -> None:
        """Empty risk dict is accepted."""
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=[],
            samples=[],
            chats=[],
            risks={},
        )

        assert result.n == 1
        assert result.mix is None
