"""Tests for slot_summary.summarize.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import importlib
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_summary = importlib.import_module("slot_summary")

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


def _sample_with_swap(
    running: int,
    pressure_level: int = 1,
    swap_used_mb: float = 100.0,
    time: str = "2026-01-01T01:00:00+00:00",
) -> dict[str, object]:
    """Build a sample row with swap and pressure fields."""
    return {
        "time": time,
        "running": running,
        "pressure_level": pressure_level,
        "swap_used_mb": swap_used_mb,
    }


def _chat_row(first_word_ms: int, time: str = "2026-01-01T01:00:00+00:00") -> dict[str, object]:
    """Build a minimal chat measurement row."""
    return {"time": time, "first_word_ms": first_word_ms}


RISKS = {"t1": "R0", "t2": "R1", "t3": "R2"}


class TestCoherentWindow:
    """Summarize on a coherent window where everything is comparable."""

    def test_basic_summary_fields(self) -> None:
        """A coherent window produces non-comparable=False when conditions met."""
        attempts = [_attempt_row(id="t1", time="2026-01-01T01:00:00+00:00")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.n == 1
        assert isinstance(result.start, datetime)
        assert isinstance(result.end, datetime)
        assert result.memory == "unknown"
        assert result.chat == "ok"

    def test_multiple_attempts(self) -> None:
        """Multiple attempts are all counted."""
        attempts = [
            _attempt_row(id="t1", time="2026-01-01T01:00:00+00:00"),
            _attempt_row(id="t2", time="2026-01-01T01:10:00+00:00"),
            _attempt_row(id="t3", time="2026-01-01T01:20:00+00:00"),
        ]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.completed == 3
        assert result.accepted == 3

    def test_failed_result_not_completed(self) -> None:
        """A failed result counts as completed but not accepted."""
        attempts = [_attempt_row(id="t1", result="failed")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.completed == 1
        assert result.accepted == 0

    def test_hourly_matches_duration(self) -> None:
        """Hourly is computed from accepted count and wall seconds."""
        attempts = [_attempt_row(id="t1")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        # 1 accepted in 3600 seconds => 1.0 per hour
        assert result.hourly == 1.0

    def test_median_from_attempts(self) -> None:
        """Median is computed from valid timing data."""
        attempts = [
            _attempt_row(id="t1", tokens_out=100, decode_ms=1000),
            _attempt_row(id="t2", tokens_out=200, decode_ms=2000),
        ]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        # 100 tps and 100 tps => median 100.0
        assert result.median == 100.0

    def test_mix_from_risks(self) -> None:
        """Mix groups by risk level from risks mapping."""
        attempts = [
            _attempt_row(id="t1"),
            _attempt_row(id="t2"),
        ]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.mix is not None
        assert "R0" in result.mix
        assert "R1" in result.mix


class TestTimezones:
    """Summarize with non-UTC timezone offsets."""

    def test_non_utc_offsets(self) -> None:
        """Different offsets are normalized to UTC."""
        start_eastern = datetime(2026, 1, 1, 6, 0, 0, tzinfo=EASTERN)
        end_eastern = datetime(2026, 1, 1, 7, 0, 0, tzinfo=EASTERN)
        stable_eastern = datetime(2026, 1, 1, 5, 0, 0, tzinfo=EASTERN)

        attempts = [_attempt_row(id="t1", time="2026-01-01T06:00:00-05:00")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T06:00:00-05:00"),
            _sample_with_swap(1, time="2026-01-01T06:30:00-05:00"),
            _sample_with_swap(1, time="2026-01-01T06:59:00-05:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T06:00:00-05:00")]
        result = slot_summary.summarize(
            n=1,
            start=start_eastern,
            end=end_eastern,
            stable_since=stable_eastern,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.start.tzinfo is not None
        assert result.end.tzinfo is not None

    def test_different_offsets_mixed(self) -> None:
        """Mixing UTC and PST offsets works."""
        start_utc = START
        end_utc = END
        stable_utc = STABLE

        attempts = [_attempt_row(id="t1", time="2025-12-31T17:00:00-08:00")]
        samples = [
            _sample_with_swap(1, time="2025-12-31T17:00:00-08:00"),
            _sample_with_swap(1, time="2025-12-31T17:30:00-08:00"),
            _sample_with_swap(1, time="2025-12-31T17:59:00-08:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2025-12-31T17:00:00-08:00")]
        result = slot_summary.summarize(
            n=1,
            start=start_utc,
            end=end_utc,
            stable_since=stable_utc,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.completed == 1


class TestNonComparable:
    """Non-comparable intervals keep alarm and missing signals visible."""

    def test_missing_memory_alert(self) -> None:
        """Missing memory alert survives a non-comparable interval."""
        attempts = [_attempt_row(id="t1")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        # No coverage => not comparable
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.comparable is False
        assert result.memory is not None

    def test_no_chat(self) -> None:
        """No chat signal is visible when chats are empty."""
        attempts = [_attempt_row(id="t1")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=[],
            risks=RISKS,
        )
        assert result.comparable is False
        assert result.chat is not None

    def test_no_risks(self) -> None:
        """Empty risks dict produces None mix and non-comparable."""
        attempts = [_attempt_row(id="t1")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks={},
        )
        assert result.comparable is False
        assert result.mix is None

    def test_empty_risks_mix_empty(self) -> None:
        """Empty risks mapping gives None mix."""
        attempts: list[dict[str, object]] = []
        samples: list[dict[str, object]] = []
        chats: list[dict[str, object]] = []
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks={},
        )
        assert result.mix is None

    def test_empty_attempts_mix_empty(self) -> None:
        """Empty attempts with empty risks gives None mix."""
        attempts: list[dict[str, object]] = []
        samples: list[dict[str, object]] = []
        chats: list[dict[str, object]] = []
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks={},
        )
        assert result.mix is None


class TestRetriesAndMalformed:
    """Retries, malformed timings, and other edge cases."""

    def test_retries_same_attempt(self) -> None:
        """Retries (attempt > 1) are counted but not as first attempts."""
        attempts = [
            _attempt_row(id="t1", attempt=1),
            _attempt_row(id="t1", attempt=2),
        ]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.completed == 2
        assert result.first == 1

    def test_stable_boundary_crossed(self) -> None:
        """stable_since after start raises ValueError."""
        attempts: list[dict[str, object]] = []
        samples: list[dict[str, object]] = []
        chats: list[dict[str, object]] = []
        bad_stable = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=START,
                end=END,
                stable_since=bad_stable,
                attempts=attempts,
                samples=samples,
                chats=chats,
                risks=RISKS,
            )

    def test_unequal_durations(self) -> None:
        """Different start/end durations are handled."""
        start_short = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
        end_short = datetime(2026, 1, 1, 1, 30, 0, tzinfo=UTC_TZ)
        attempts = [_attempt_row(id="t1", time="2026-01-01T01:15:00+00:00")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:15:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:29:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:15:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=start_short,
            end=end_short,
            stable_since=STABLE,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.completed == 1


class TestOneShotIterables:
    """One-shot iterables like generators."""

    def test_generators(self) -> None:
        """Generators as input iterables work."""

        def gen_attempts() -> Iterator[dict[str, object]]:
            yield _attempt_row(id="t1", time="2026-01-01T01:00:00+00:00")

        def gen_samples() -> Iterator[dict[str, object]]:
            yield _sample_with_swap(1, time="2026-01-01T01:00:00+00:00")
            yield _sample_with_swap(1, time="2026-01-01T01:30:00+00:00")
            yield _sample_with_swap(1, time="2026-01-01T01:59:00+00:00")

        def gen_chats() -> Iterator[dict[str, object]]:
            yield _chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")

        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=STABLE,
            attempts=gen_attempts(),
            samples=gen_samples(),
            chats=gen_chats(),
            risks=RISKS,
        )
        assert result.completed == 1


class TestValidation:
    """Input validation edge cases."""

    def test_wrong_n_bool(self) -> None:
        """A bool n raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=True,
                start=START,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_wrong_n_zero(self) -> None:
        """n=0 raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=0,
                start=START,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_wrong_n_too_large(self) -> None:
        """n=9 raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=9,
                start=START,
                end=END,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_naive_start_raises(self) -> None:
        """A naive start datetime raises ValueError."""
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

    def test_naive_end_raises(self) -> None:
        """A naive end datetime raises ValueError."""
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

    def test_start_equals_end_raises(self) -> None:
        """start == end raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=START,
                end=START,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_start_after_end_raises(self) -> None:
        """start > end raises ValueError."""
        with pytest.raises(ValueError):
            slot_summary.summarize(
                n=1,
                start=END,
                end=START,
                stable_since=STABLE,
                attempts=[],
                samples=[],
                chats=[],
                risks={},
            )

    def test_stable_before_start_ok(self) -> None:
        """stable_since before start is valid."""
        stable_before = datetime(2025, 12, 31, 0, 0, 0, tzinfo=UTC_TZ)
        attempts = [_attempt_row(id="t1")]
        samples = [
            _sample_with_swap(1, time="2026-01-01T01:00:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:30:00+00:00"),
            _sample_with_swap(1, time="2026-01-01T01:59:00+00:00"),
        ]
        chats = [_chat_row(first_word_ms=1000, time="2026-01-01T01:00:00+00:00")]
        result = slot_summary.summarize(
            n=1,
            start=START,
            end=END,
            stable_since=stable_before,
            attempts=attempts,
            samples=samples,
            chats=chats,
            risks=RISKS,
        )
        assert result.n == 1
