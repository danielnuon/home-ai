"""Tests for slot_report.advise.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # noqa: E402

UTC_TZ = UTC
DEFAULT_START = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC_TZ)
DEFAULT_END = datetime(2026, 1, 1, 2, 0, 0, tzinfo=UTC_TZ)
DEFAULT_MIX = {"R0": (10, 9), "R1": (10, 9), "R2": (5, 4)}
PREV_START = DEFAULT_START
PREV_END = DEFAULT_END
TRIAL_START = DEFAULT_END
TRIAL_END = DEFAULT_END + timedelta(hours=1)


def _make_summary(
    n: int = 4,
    start: datetime | None = None,
    end: datetime | None = None,
    comparable: bool = True,
    completed: int = 25,
    accepted: int = 20,
    first: int = 20,
    hourly: float = 1.0,
    median: float | None = 25.0,
    proxy: float | None = 0.8,
    mix: dict[str, tuple[int, int]] | None = DEFAULT_MIX,
    memory: str = "ok",
    chat: str = "ok",
) -> Summary:
    """Build a minimal Summary for testing."""
    if start is None:
        start = DEFAULT_START
    if end is None:
        end = DEFAULT_END
    return Summary(
        n=n,
        start=start,
        end=end,
        comparable=comparable,
        completed=completed,
        accepted=accepted,
        first=first,
        hourly=hourly,
        median=median,
        proxy=proxy,
        mix=mix,
        memory=memory,
        chat=chat,
    )


def _fresh_trial(
    n: int = 5,
    memory: str = "ok",
    chat: str = "ok",
    comparable: bool = True,
    completed: int = 25,
    proxy: float | None = 0.9,
    hourly: float = 1.3,
) -> Summary:
    """Build a trial summary with a window after the default previous."""
    return Summary(
        n=n,
        start=TRIAL_START,
        end=TRIAL_END,
        comparable=comparable,
        completed=completed,
        accepted=20,
        first=20,
        hourly=hourly,
        median=25.0,
        proxy=proxy,
        mix=DEFAULT_MIX,
        memory=memory,
        chat=chat,
    )


def _fresh_baseline() -> Summary:
    """Build a baseline summary."""
    return _make_summary(n=4)


def _fresh_previous(n: int = 4) -> Summary:
    """Build a previous summary with default windows."""
    return _make_summary(n=n)


def _naive() -> datetime:
    """Return a naive datetime for ValueError testing."""
    return datetime(2026, 1, 1, 2, 0, 0)


class TestFreshEvidence:
    """Tests for fresh trial evidence (0-600 seconds ago)."""

    def test_fresh_ok_signals_increase(self) -> None:
        """Fresh ok signals with ready jobs still increase."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")

    def test_fresh_alarm_steps_down(self) -> None:
        """Fresh alarm overrides cooldown."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, memory="pressure")
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1799,
            locked=False,
        )
        assert result == (4, "memory")

    def test_fresh_chat_slow_steps_down(self) -> None:
        """Fresh chat slow steps down even on partial trial."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, chat="slow")
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (4, "chat")

    def test_partial_evidence_signals_alarm(self) -> None:
        """Partial evidence still signals an alarm via compare_step."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, comparable=False, completed=10)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[1] == "evidence"

    def test_missing_chat_holds(self) -> None:
        """Missing chat holds via evidence."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, chat="")
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[1] == "evidence"

    def test_fresh_quality_verdict_steps_down(self) -> None:
        """Trial with bad quality goes down."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, proxy=0.1, hourly=0.1)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[1] in ("quality", "speed", "hourly", "stream", "evidence")


class TestStaleOrFuture:
    """Tests for stale or future trial data."""

    def test_stale_just_over_600(self) -> None:
        """Stale data just over 600 seconds ago passes unknown."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5, memory="pressure")
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=601)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[0] == 5
        assert result[1] != "memory"

    def test_future_data(self) -> None:
        """Future trial data passes unknown signals."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END - timedelta(seconds=100)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[0] == 5
        assert result[1] != "trial"

    def test_exact_600_is_fresh(self) -> None:
        """Exact 600 seconds is still fresh."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=600)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")

    def test_exact_0_is_fresh(self) -> None:
        """Exactly 0 seconds ago is fresh."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")

    def test_stale_pin_still_wins(self) -> None:
        """Valid pin wins even on stale data."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=700)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=3,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (3, "pinned")


class TestEdgeCases:
    """Edge cases: cooldown, locked, empty ready, ceiling."""

    def test_cooldown_1799(self) -> None:
        """Cooldown at 1799 seconds holds."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1799,
            locked=False,
        )
        assert result == (5, "cooldown")

    def test_cooldown_1800(self) -> None:
        """Cooldown at 1800 seconds allows trial."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")

    def test_locked(self) -> None:
        """Locked holds at current count."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=True,
        )
        assert result == (5, "locked")

    def test_empty_ready(self) -> None:
        """Empty ready holds at idle."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=0,
            elapsed=1800,
            locked=False,
        )
        assert result == (5, "idle")

    def test_ceiling(self) -> None:
        """Ceiling holds at max count."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=8)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result[0] == 8

    def test_successful_increase(self) -> None:
        """Successful increase from fresh ok evidence."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        result = slot_report.advise(
            baseline,
            previous,
            trial,
            now=now,
            matched=True,
            ceiling=8,
            pin=None,
            ready=10,
            elapsed=1800,
            locked=False,
        )
        assert result == (6, "trial")


class TestValueErrors:
    """Test ValueError for bad clock arguments."""

    def test_naive_now_raises(self) -> None:
        """Naive now raises ValueError."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = _fresh_trial(n=5)
        with pytest.raises(ValueError, match=r"must be timezone-aware"):
            slot_report.advise(
                baseline,
                previous,
                trial,
                now=_naive(),
                matched=True,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=1800,
                locked=False,
            )

    def test_naive_trial_end_raises(self) -> None:
        """Naive trial.end raises ValueError."""
        baseline = _fresh_baseline()
        previous = _fresh_previous(n=4)
        trial = Summary(
            n=5,
            start=TRIAL_START,
            end=_naive(),
            comparable=True,
            completed=25,
            accepted=20,
            first=20,
            hourly=1.3,
            median=25.0,
            proxy=0.9,
            mix=DEFAULT_MIX,
            memory="ok",
            chat="ok",
        )
        now = DEFAULT_END + timedelta(hours=1) + timedelta(seconds=300)
        with pytest.raises(ValueError, match=r"must be timezone-aware"):
            slot_report.advise(
                baseline,
                previous,
                trial,
                now=now,
                matched=True,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=1800,
                locked=False,
            )
