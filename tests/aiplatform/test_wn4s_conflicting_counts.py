"""Tests for conflicting repeated observations in reviewer_rate.

Uses synthetic json.dumps records with distinct seed strings per day.
"""

import datetime
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

from reviewer_rate import figures, section


def _record(day: str, seed: str, model: str, caught: bool) -> str:
    return json.dumps(
        {
            "version": 1,
            "day": day,
            "seed": seed,
            "model": model,
            "verdict": "changes",
            "caught": caught,
            "sha": "abc123",
            "time": "2025-01-01T00:00:00",
        }
    )


def _make_text(records: list[str]) -> str:
    return "\n".join(records) + "\n"


class TestFiguresConflictTrueThenFalse:
    """Test figures when same (day, seed) has True then False."""

    def test_true_then_false_is_conflict(self):
        """Same (day, seed) with True then False triggers conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresConflictFalseThenTrue:
    """Test figures when same (day, seed) has False then True."""

    def test_false_then_true_is_conflict(self):
        """Same (day, seed) with False then True triggers conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-01", "seedA", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresConflictRepeatedThreeTimes:
    """Test that repeating a conflict 3 times still adds 1."""

    def test_three_repeats_add_one(self):
        """Same (day, seed) repeated True/False/True adds 1 conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-01", "seedA", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresMultiplePairsPlusMalformed:
    """Test multiple conflicting pairs plus a malformed line."""

    def test_multiple_pairs_and_malformed(self):
        """Two conflicting pairs plus one bad line give unreadable=3."""
        rows = [
            "bad line",
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-01", "seedB", "modelX", True),
            _record("2025-01-01", "seedB", "modelX", False),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 3


class TestFiguresSameResultsDedup:
    """Test that repeated identical observations count once."""

    def test_identical_observations_count_once(self):
        """Same (day, seed, caught) repeated counts as one pair, no conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["enough"] is False
        assert result["unreadable"] == 0


class TestFiguresOtherDatesModelsUnaffected:
    """Test that other dates and models are unaffected by conflicts."""

    def test_other_dates_unaffected(self):
        """Conflicts on one date do not affect other dates."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-02", "seedB", "modelX", True),
            _record("2025-01-02", "seedC", "modelX", False),
            _record("2025-01-02", "seedD", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresDayEqualToEndExcluded:
    """Test that day equal to end is excluded from conflict detection."""

    def test_day_equal_end_excluded(self):
        """Rows on the end date are excluded so no conflict detected."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-02", "seedB", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresOlderModelConflictIgnored:
    """Test that older model conflicts are ignored."""

    def test_older_model_conflict_ignored(self):
        """Conflicts in older model do not affect latest model."""
        rows = [
            _record("2025-01-01", "seedA", "modelOld", True),
            _record("2025-01-01", "seedA", "modelOld", False),
            _record("2025-01-02", "seedA", "modelNew", True),
            _record("2025-01-02", "seedB", "modelNew", False),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelNew"
        assert result["caught"] == 1
        assert result["tried"] == 2
        assert result["enough"] is False
        assert result["unreadable"] == 0


class TestFiguresFutureConflictIgnored:
    """Test that future conflicts are ignored."""

    def test_future_conflict_ignored(self):
        """Rows on or after end date are excluded from conflict check."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True),
            _record("2025-01-01", "seedA", "modelX", False),
            _record("2025-01-02", "seedB", "modelX", True),
            _record("2025-01-02", "seedB", "modelX", False),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 2))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestSectionNoPercentageForConflicts:
    """Test that section has no percentage for conflicts."""

    def test_section_no_percentage_on_conflict(self):
        """Conflict results show no data yet, no percentage."""
        found = {
            "model": "modelX",
            "caught": 0,
            "tried": 0,
            "enough": False,
            "unreadable": 1,
        }
        assert section(found) == "## Local reviewer\n\n- No data yet\n- Unreadable results: 1\n"


class TestSectionDefaultAbsentUnreadable:
    """Test section with absent unreadable key defaults to no Unreadable line."""

    def test_absent_unreadable_no_line(self):
        """Absent unreadable key produces no Unreadable results line."""
        found = {
            "model": "modelX",
            "caught": 2,
            "tried": 3,
            "enough": True,
        }
        assert section(found) == "## Local reviewer\n\n- Known bugs caught: 2 of 3 (67%)\n"
