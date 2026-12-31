"""Tests for slot_coverage.covers_attempts elapsed-edge and overflow cases.

Exercises wall_s margins, clock overflow, one-shot generators, and
naive-timestamp rejection with real dicts.
"""

import importlib
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_coverage = importlib.import_module("slot_coverage")

STABLE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def _row(
    lane: str = "local",
    job: str = "code",
    result: str = "review",
    id: Any = "t1",
    attempt: Any = 1,
    wall_s: Any = 0.5,
    time: Any = "2026-01-01T00:00:01.5+00:00",
) -> dict[str, Any]:
    """Build a minimal mapping row."""
    return {
        "lane": lane,
        "job": job,
        "result": result,
        "id": id,
        "attempt": attempt,
        "wall_s": wall_s,
        "time": time,
    }


class TestWallSMargins:
    """Precise wall_s margin tests using one-shot generators."""

    def test_wall_s_half_with_exact_one_point_five_elapsed(self) -> None:
        """wall_s=0.5 with exactly 1.5 elapsed returns True via generator."""

        def gen() -> Any:
            yield _row(wall_s=0.5, time="2026-01-01T00:00:01.5+00:00")

        assert slot_coverage.covers_attempts(gen(), STABLE) is True

    def test_wall_s_half_with_one_microsecond_short(self) -> None:
        """wall_s=0.5 with 1.499999 elapsed (one microsecond short) returns False."""

        def gen() -> Any:
            yield _row(wall_s=0.5, time="2026-01-01T00:00:01.499999+00:00")

        assert slot_coverage.covers_attempts(gen(), STABLE) is False

    def test_wall_s_one_with_two_seconds_elapsed(self) -> None:
        """wall_s=1 with exactly 2 seconds elapsed returns True via generator."""

        def gen() -> Any:
            yield _row(wall_s=1, time="2026-01-01T00:00:02+00:00")

        assert slot_coverage.covers_attempts(gen(), STABLE) is True


class TestClockOverflow:
    """Test overflow handling for extreme timestamps."""

    def test_year_one_plus_fourteen_offset(self) -> None:
        """Year 1 timestamp with +14:00 offset causes overflow and returns False."""

        def gen() -> Any:
            row = _row()
            row["time"] = "0001-01-01T00:00:00+14:00"
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is False

    def test_year_9999_final_second_minus_twelve_offset(self) -> None:
        """Year 9999 final second with -12:00 offset causes overflow and returns False."""

        def gen() -> Any:
            row = _row()
            row["time"] = "9999-12-31T23:59:59-12:00"
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is False


class TestEnormousWallS:
    """Test with wall_s that exceeds any reasonable elapsed time."""

    def test_enormous_wall_s_with_ten_seconds_elapsed(self) -> None:
        """wall_s=10**350 with only 10 seconds elapsed returns False via generator."""

        def gen() -> Any:
            row = _row()
            row["wall_s"] = 10**350
            row["time"] = "2026-01-01T00:00:10+00:00"
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is False


class TestNaiveTimestamp:
    """Test that naive timestamps are rejected even when they would be inside."""

    def test_naive_timestamp_rejected(self) -> None:
        """A naive timestamp (no offset) is rejected even when local time would be inside."""

        def gen() -> Any:
            row = _row()
            row["time"] = "2026-01-01T00:00:10"
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is False


class TestResultVariants:
    """Test with result 'review' and 'failed' using one-shot generators."""

    def test_review_result_with_generator(self) -> None:
        """A review result counts as valid via one-shot generator."""

        def gen() -> Any:
            yield _row(result="review")

        assert slot_coverage.covers_attempts(gen(), STABLE) is True

    def test_failed_result_with_generator(self) -> None:
        """A failed result counts as valid via one-shot generator."""

        def gen() -> Any:
            yield _row(result="failed")

        assert slot_coverage.covers_attempts(gen(), STABLE) is True


class TestRealDictsWithTimeOnly:
    """Test with real dicts containing only the time field set explicitly."""

    def test_real_dict_with_time_only(self) -> None:
        """An independent real dict with time field set returns True."""

        def gen() -> Any:
            row: dict[str, Any] = {
                "lane": "local",
                "job": "code",
                "result": "review",
                "id": "t1",
                "attempt": 1,
                "wall_s": 0.5,
                "time": "2026-01-01T00:00:01.5+00:00",
            }
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is True


class TestAwareStableSince:
    """Test with aware stable_since datetime."""

    def test_aware_stable_since_with_generator(self) -> None:
        """An aware stable_since works correctly with one-shot generator."""

        def gen() -> Any:
            yield _row()

        assert slot_coverage.covers_attempts(gen(), STABLE) is True


class TestAllRequiredFields:
    """Test that all required fields are present: lane local, job code, nonblank id, attempt 1."""

    def test_all_required_fields_via_generator(self) -> None:
        """All required fields present returns True via one-shot generator."""

        def gen() -> Any:
            row: dict[str, Any] = {
                "lane": "local",
                "job": "code",
                "result": "review",
                "id": "t1",
                "attempt": 1,
                "wall_s": 0.5,
                "time": "2026-01-01T00:00:01.5+00:00",
            }
            yield row

        assert slot_coverage.covers_attempts(gen(), STABLE) is True
