"""Tests for ZoneInfo fold behaviour in slot_coverage.covers_attempts.

Exercises the 2026-11-01 America/New_York fall-back transition, fixed offsets,
generator inputs and duplicate-rejection.
"""

import importlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_coverage = importlib.import_module("slot_coverage")


def _completion_row(
    time: str = "2026-11-01T06:30:05+00:00",
    wall_s: float = 5.0,
) -> dict:
    """Return a single synthetic local-code completion row."""
    return {
        "id": "t1",
        "attempt": 1,
        "lane": "local",
        "job": "code",
        "result": "review",
        "time": time,
        "wall_s": wall_s,
    }


class TestZoneInfoFold:
    """Use ZoneInfo with fold=0 (EDT) and fold=1 (EST)."""

    def test_fold0_covers_063005(self) -> None:
        """fold=0 stable_since is EDT; 06:30:05 UTC is 3605 s away so True."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=0,
        )
        row = _completion_row("2026-11-01T06:30:05+00:00")
        assert slot_coverage.covers_attempts([row], stable) is True

    def test_fold1_covers_063005(self) -> None:
        """fold=1 stable_since is EST; 06:30:05 UTC is 5 s away so False."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=1,
        )
        row = _completion_row("2026-11-01T06:30:05+00:00")
        assert slot_coverage.covers_attempts([row], stable) is False

    def test_fold1_covers_063006(self) -> None:
        """fold=1 stable_since is EST; 06:30:06 UTC is 6 s away so True."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=1,
        )
        row = _completion_row("2026-11-01T06:30:06+00:00")
        assert slot_coverage.covers_attempts([row], stable) is True


class TestFixedOffsets:
    """Independent control via fixed UTC offsets -04 and -05."""

    def test_offset_minus4_covers(self) -> None:
        """UTC-4 stable_since 05:30 UTC; 06:30:05 is 3605 s away so True."""
        stable = datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-4)))
        row = _completion_row("2026-11-01T06:30:05+00:00")
        assert slot_coverage.covers_attempts([row], stable) is True

    def test_offset_minus5_covers(self) -> None:
        """UTC-5 stable_since 06:30 UTC; 06:30:05 is 5 s away so False."""
        stable = datetime(2026, 11, 1, 1, 30, tzinfo=timezone(timedelta(hours=-5)))
        row = _completion_row("2026-11-01T06:30:05+00:00")
        assert slot_coverage.covers_attempts([row], stable) is False


class TestGeneratorInput:
    """covers_attempts must accept a generator of rows."""

    def test_generator_fold1_covers_063006(self) -> None:
        """Generator yielding one row with fold=1 and 06:30:06 returns True."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=1,
        )

        def gen() -> dict:
            yield _completion_row("2026-11-01T06:30:06+00:00")

        assert slot_coverage.covers_attempts(gen(), stable) is True

    def test_generator_fold0_covers_063005(self) -> None:
        """Generator yielding one row with fold=0 and 06:30:05 returns True."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=0,
        )

        def gen() -> dict:
            yield _completion_row("2026-11-01T06:30:05+00:00")

        assert slot_coverage.covers_attempts(gen(), stable) is True


class TestDuplicateRejection:
    """Duplicate (id, attempt) pairs must be rejected."""

    def test_duplicate_fold0_rejected(self) -> None:
        """Two rows with same id and attempt cause rejection with fold=0."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=0,
        )
        rows = [
            _completion_row("2026-11-01T06:30:05+00:00"),
            _completion_row("2026-11-01T06:30:05+00:00"),
        ]
        assert slot_coverage.covers_attempts(rows, stable) is False

    def test_duplicate_fold1_rejected(self) -> None:
        """Two rows with same id and attempt cause rejection with fold=1."""
        stable = datetime(
            2026,
            11,
            1,
            1,
            30,
            tzinfo=ZoneInfo("America/New_York"),
            fold=1,
        )
        rows = [
            _completion_row("2026-11-01T06:30:06+00:00"),
            _completion_row("2026-11-01T06:30:06+00:00"),
        ]
        assert slot_coverage.covers_attempts(rows, stable) is False
