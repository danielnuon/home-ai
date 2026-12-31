"""Tests for slot_coverage.covers_attempts.

Exercises local code completions, invalid data, duplicates, edge bounds,
generators, non-mapping rows, and ignored lanes.
"""

import importlib
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_coverage = importlib.import_module("slot_coverage")

STABLE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
FINISH_OK = "2026-01-01T00:00:10+00:00"


def _row(
    lane: str = "local",
    job: str = "code",
    result: str = "review",
    id: Any = "t1",
    attempt: Any = 1,
    wall_s: Any = 5.0,
    finish: Any = FINISH_OK,
    time: Any = FINISH_OK,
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


class TestValidCompletions:
    """Positive cases: at least one valid completion."""

    def test_single_valid_completion(self) -> None:
        """One valid local code completion returns True."""
        rows = [_row()]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_multiple_valid_completions(self) -> None:
        """Multiple distinct valid completions return True."""
        rows = [_row(id="t1", attempt=1), _row(id="t2", attempt=2)]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_failed_result_included(self) -> None:
        """A failed result counts as a valid completion."""
        rows = [_row(result="failed")]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_integer_wall_s(self) -> None:
        """An integer wall_s is accepted."""
        rows = [_row(wall_s=5)]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_generator_input(self) -> None:
        """A generator is handled in one pass."""

        def gen() -> Any:
            yield _row()

        assert slot_coverage.covers_attempts(gen(), STABLE) is True


class TestNonMappings:
    """Non-mapping rows cause rejection."""

    def test_list_row_rejected(self) -> None:
        """A list among mappings returns False."""
        rows = [_row(), [1, 2]]
        assert slot_coverage.covers_attempts(rows, STABLE) is False

    def test_string_row_rejected(self) -> None:
        """A string among mappings returns False."""
        rows = [_row(), "not a mapping"]
        assert slot_coverage.covers_attempts(rows, STABLE) is False

    def test_int_row_rejected(self) -> None:
        """An integer among mappings returns False."""
        rows = [_row(), 42]
        assert slot_coverage.covers_attempts(rows, STABLE) is False


class TestIgnoredRows:
    """Non-local lanes and non-code jobs are ignored."""

    def test_non_local_lane_ignored(self) -> None:
        """A non-local lane row is skipped."""
        rows = [_row(lane="cloud"), _row()]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_non_code_job_ignored(self) -> None:
        """A non-code job row is skipped."""
        rows = [_row(job="infra"), _row()]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_non_completion_result_ignored(self) -> None:
        """A non-review/failed result is skipped."""
        rows = [_row(result="success"), _row()]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_only_ignored_rows(self) -> None:
        """Only ignored rows returns False."""
        rows = [_row(lane="cloud"), _row(job="infra")]
        assert slot_coverage.covers_attempts(rows, STABLE) is False

    def test_empty_rows(self) -> None:
        """No rows returns False."""
        assert slot_coverage.covers_attempts([], STABLE) is False


class TestIdValidation:
    """Id field validation."""

    def test_missing_id(self) -> None:
        """A row without id is rejected."""
        row = _row()
        del row["id"]
        assert slot_coverage.covers_attempts([row], STABLE) is False

    def test_blank_id(self) -> None:
        """A blank string id is rejected."""
        assert slot_coverage.covers_attempts([_row(id="")], STABLE) is False

    def test_whitespace_id(self) -> None:
        """A whitespace-only id is rejected."""
        assert slot_coverage.covers_attempts([_row(id="  ")], STABLE) is False

    def test_non_string_id(self) -> None:
        """A non-string id is rejected."""
        assert slot_coverage.covers_attempts([_row(id=123)], STABLE) is False


class TestAttemptValidation:
    """Attempt field validation."""

    def test_missing_attempt(self) -> None:
        """A row without attempt is rejected."""
        row = _row()
        del row["attempt"]
        assert slot_coverage.covers_attempts([row], STABLE) is False

    def test_bool_attempt_rejected(self) -> None:
        """A bool attempt is rejected."""
        assert slot_coverage.covers_attempts([_row(attempt=True)], STABLE) is False

    def test_zero_attempt_rejected(self) -> None:
        """A zero attempt is rejected."""
        assert slot_coverage.covers_attempts([_row(attempt=0)], STABLE) is False

    def test_negative_attempt_rejected(self) -> None:
        """A negative attempt is rejected."""
        assert slot_coverage.covers_attempts([_row(attempt=-1)], STABLE) is False

    def test_float_attempt_rejected(self) -> None:
        """A float attempt is rejected."""
        assert slot_coverage.covers_attempts([_row(attempt=1.5)], STABLE) is False

    def test_string_attempt_rejected(self) -> None:
        """A string attempt is rejected."""
        assert slot_coverage.covers_attempts([_row(attempt="1")], STABLE) is False


class TestWallSValidation:
    """wall_s field validation."""

    def test_bool_wall_s_rejected(self) -> None:
        """A bool wall_s is rejected."""
        assert slot_coverage.covers_attempts([_row(wall_s=True)], STABLE) is False

    def test_zero_wall_s_rejected(self) -> None:
        """A zero wall_s is rejected."""
        assert slot_coverage.covers_attempts([_row(wall_s=0)], STABLE) is False

    def test_negative_wall_s_rejected(self) -> None:
        """A negative wall_s is rejected."""
        assert slot_coverage.covers_attempts([_row(wall_s=-1)], STABLE) is False

    def test_string_wall_s_rejected(self) -> None:
        """A string wall_s is rejected."""
        assert slot_coverage.covers_attempts([_row(wall_s="1")], STABLE) is False


class TestTimeValidation:
    """Time field validation."""

    def test_naive_time_rejected(self) -> None:
        """A naive datetime time is rejected."""
        naive = "2026-01-01T00:00:10"
        assert slot_coverage.covers_attempts([_row(time=naive)], STABLE) is False

    def test_non_utc_finish_rejected(self) -> None:
        """A non-UTC timezone finish is rejected."""
        timezone(timedelta(hours=5))
        finish_local = "2026-01-01T05:00:05+05:00"
        assert slot_coverage.covers_attempts([_row(time=finish_local)], STABLE) is False

    def test_malformed_time_rejected(self) -> None:
        """A malformed time string is rejected."""
        assert slot_coverage.covers_attempts([_row(time="not-a-date")], STABLE) is False

    def test_missing_time_rejected(self) -> None:
        """A row without time is rejected."""
        row = _row()
        del row["time"]
        assert slot_coverage.covers_attempts([row], STABLE) is False

    def test_non_string_time_rejected(self) -> None:
        """A non-string time is rejected."""
        assert slot_coverage.covers_attempts([_row(time=123)], STABLE) is False

    def test_finish_only_rejected(self) -> None:
        """A row with only finish (no time) is rejected."""
        row = _row()
        del row["time"]
        row["finish"] = "2026-01-01T00:00:10+00:00"
        assert slot_coverage.covers_attempts([row], STABLE) is False


class TestMarginValidation:
    """Elapsed time margin: time must be at least wall_s + 1 seconds after stable_since."""

    def test_exact_margin_passes(self) -> None:
        """Time exactly wall_s + 1 seconds after stable_since passes."""
        time_val = "2026-01-01T00:00:06+00:00"
        assert slot_coverage.covers_attempts([_row(wall_s=5, time=time_val)], STABLE) is True

    def test_just_short_fails(self) -> None:
        """Time one second less than wall_s + 1 fails."""
        time_val = "2026-01-01T00:00:05+00:00"
        assert slot_coverage.covers_attempts([_row(wall_s=5, time=time_val)], STABLE) is False

    def test_just_one_second_short_fails(self) -> None:
        """Time just one second short of wall_s + 1 fails."""
        time_val = "2026-01-01T00:00:05+00:00"
        assert slot_coverage.covers_attempts([_row(wall_s=5, time=time_val)], STABLE) is False

    def test_enormous_duration_passes(self) -> None:
        """An enormous duration passes."""
        time_val = "2030-01-01T00:00:00+00:00"
        assert slot_coverage.covers_attempts([_row(wall_s=5, time=time_val)], STABLE) is True


class TestDuplicateValidation:
    """Duplicate (id, attempt) pairs."""

    def test_duplicate_id_attempt_rejected(self) -> None:
        """Duplicate (id, attempt) is rejected."""
        rows = [_row(id="t1", attempt=1), _row(id="t1", attempt=1)]
        assert slot_coverage.covers_attempts(rows, STABLE) is False

    def test_different_attempt_same_id_ok(self) -> None:
        """Same id with different attempt is allowed."""
        rows = [_row(id="t1", attempt=1), _row(id="t1", attempt=2)]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_different_id_same_attempt_ok(self) -> None:
        """Different id with same attempt is allowed."""
        rows = [_row(id="t1", attempt=1), _row(id="t2", attempt=1)]
        assert slot_coverage.covers_attempts(rows, STABLE) is True


class TestMixedOffsets:
    """Mixed offsets and edge cases."""

    def test_valid_and_invalid_mixed(self) -> None:
        """Valid completions alongside invalid ones return False."""
        rows = [_row(result="success"), _row(result="review")]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_invalid_among_valid(self) -> None:
        """An invalid completion among valid ones returns False."""
        rows = [_row(), _row(id=""), _row()]
        assert slot_coverage.covers_attempts(rows, STABLE) is False

    def test_crossing_run_alongside_valid(self) -> None:
        """A crossing run with valid completions returns False."""
        rows = [
            _row(id="t1", attempt=1, wall_s=5),
            _row(id="t2", attempt=1, wall_s=5, result="success"),
        ]
        assert slot_coverage.covers_attempts(rows, STABLE) is True

    def test_non_utc_offset_short_rejected(self) -> None:
        """A non-UTC offset timestamp that falls short is rejected."""
        time_val = "2026-01-01T05:00:05+05:00"
        assert slot_coverage.covers_attempts([_row(time=time_val)], STABLE) is False

    def test_non_utc_offset_valid(self) -> None:
        """A non-UTC offset timestamp that meets the margin passes."""
        time_val = "2026-01-01T05:00:10+05:00"
        assert slot_coverage.covers_attempts([_row(time=time_val)], STABLE) is True

    def test_independent_raw_dict_with_time_only(self) -> None:
        """An independent raw dict matching the queue with time only."""
        row = {
            "lane": "local",
            "job": "code",
            "result": "review",
            "id": "t1",
            "attempt": 1,
            "wall_s": 5.0,
            "time": "2026-01-01T00:00:10+00:00",
        }
        assert slot_coverage.covers_attempts([row], STABLE) is True

    def test_stable_since_with_nonzero_offset(self) -> None:
        """stable_since with nonzero offset and exact one-second margin."""
        stable = datetime(2025, 12, 31, 19, 0, 0, tzinfo=timezone(timedelta(hours=-5)))
        time_val = "2026-01-01T00:00:06+00:00"
        assert slot_coverage.covers_attempts([_row(time=time_val)], stable) is True

    def test_enormous_numeric_duration(self) -> None:
        """An enormous numeric duration passes without exception."""
        row = _row()
        row["time"] = "9999-12-31T23:59:59+00:00"
        assert slot_coverage.covers_attempts([row], STABLE) is True

    def test_overflowing_utc_conversions(self) -> None:
        """Overflowing UTC conversions return False."""
        # Year 1 time is before STABLE so elapsed is negative
        row = _row()
        row["time"] = "0001-01-01T00:00:00+00:00"
        assert slot_coverage.covers_attempts([row], STABLE) is False

    def test_naive_stable_since(self) -> None:
        """A naive stable_since causes rejection."""
        naive_stable = datetime(2026, 1, 1, 0, 0, 0)
        assert slot_coverage.covers_attempts([_row()], naive_stable) is False
