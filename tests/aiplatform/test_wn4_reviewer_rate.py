"""Tests for reviewer_rate figures and section functions.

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


class TestFiguresNoValues:
    """Test figures with empty input."""

    def test_empty_text_returns_none(self):
        """Empty text returns None."""
        assert figures("", datetime.date(2025, 1, 3)) is None


class TestFiguresAllInvalid:
    """Test figures when all lines are invalid - problems exist so dict returned."""

    def test_all_invalid_returns_dict_with_problems(self):
        """All invalid lines produce a dict with problems count."""
        text = _make_text(["not json"])
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] is None
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["unreadable"] == 1


class TestFiguresValidPlusUnreadable:
    """Test figures with valid rows plus parse problems."""

    def test_valid_rows_with_problems(self):
        """Valid rows with bad lines return stats and problem count."""
        text = _make_text(
            [
                "bad line",
                _record("2025-01-02", "seedA", "modelX", True),
            ]
        )
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestFiguresInclusivePreviousDayVsEndExcluded:
    """Test that end is excluded: rows on end are not kept."""

    def test_rows_on_end_date_are_excluded(self):
        """Rows on the end date are excluded from kept results."""
        text = _make_text(
            [
                _record("2025-01-02", "seedA", "modelX", True),
                _record("2025-01-03", "seedB", "modelX", True),
            ]
        )
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["model"] == "modelX"

    def test_no_rows_before_end(self):
        """No rows before end returns None when no problems."""
        text = _make_text(
            [
                _record("2025-01-03", "seedA", "modelX", True),
            ]
        )
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is None


class TestFiguresCurrentModelOnly:
    """Test that only the latest model's results are used."""

    def test_latest_model_only(self):
        """Only the newest model's results appear in brake_results."""
        rows = [
            _record("2025-01-01", "seedA", "modelOld", True),
            _record("2025-01-01", "seedB", "modelOld", True),
            _record("2025-01-02", "seedC", "modelNew", True),
            _record("2025-01-02", "seedD", "modelNew", False),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelNew"
        assert result["caught"] == 1
        assert result["tried"] == 2


class TestFigures40AttemptsFirstTenCaught:
    """40 attempts: first 10 caught, then 30 missed give 0/30.

    brake_results gives 40 bools, window takes last 30 = all missed.
    """

    def test_ten_caught_thirty_missed(self):
        """First 10 caught, last 30 missed yields 0/30 in the window."""
        rows = []
        for i in range(10):
            rows.append(_record("2025-01-02", f"seed{i:02d}", "modelX", True))
        for i in range(10, 40):
            rows.append(_record("2025-01-02", f"seed{i:02d}", "modelX", False))
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["caught"] == 0
        assert result["tried"] == 30
        assert result["enough"] is True

    def test_thirty_caught_zero_missed(self):
        """30 caught gives 30/30 with enough=True."""
        rows = [_record("2025-01-02", f"seed{i:02d}", "modelX", True) for i in range(30)]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["caught"] == 30
        assert result["tried"] == 30
        assert result["enough"] is True


class TestFiguresTwoOutOfThreeIs67Percent:
    """Two out of three is 67%."""

    def test_two_of_three(self):
        """2 caught of 3 tried rounds to 67%."""
        rows = [
            _record("2025-01-02", "seedA", "modelX", True),
            _record("2025-01-02", "seedB", "modelX", False),
            _record("2025-01-02", "seedC", "modelX", True),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["caught"] == 2
        assert result["tried"] == 3


class TestSectionNoDataYet:
    """Test section text when there is no data."""

    def test_none_returns_no_data(self):
        """None input produces the no-data heading."""
        assert section(None) == "## Local reviewer\n\n- No data yet\n"

    def test_zero_tried_returns_no_data(self):
        """Zero tried produces the no-data heading."""
        found = {"model": None, "caught": 0, "tried": 0, "enough": False, "unreadable": 0}
        assert section(found) == "## Local reviewer\n\n- No data yet\n"


class TestSectionCatchRate:
    """Test section text with catch rate output."""

    def test_basic_rate(self):
        """Basic rate output with 2 of 3."""
        found = {
            "model": "modelX",
            "caught": 2,
            "tried": 3,
            "enough": True,
            "unreadable": 0,
        }
        assert section(found) == "## Local reviewer\n\n- Known bugs caught: 2 of 3 (67%)\n"

    def test_too_few_to_judge(self):
        """Too few to judge line appears when not enough samples."""
        found = {
            "model": "modelX",
            "caught": 1,
            "tried": 5,
            "enough": False,
            "unreadable": 0,
        }
        assert (
            section(found)
            == "## Local reviewer\n\n- Known bugs caught: 1 of 5 (20%)\n- Too few to judge yet\n"
        )

    def test_with_unreadable(self):
        """Unreadable results line appears when problems exist."""
        found = {
            "model": "modelX",
            "caught": 0,
            "tried": 10,
            "enough": True,
            "unreadable": 3,
        }
        assert (
            section(found)
            == "## Local reviewer\n\n- Known bugs caught: 0 of 10 (0%)\n- Unreadable results: 3\n"
        )

    def test_no_model_no_tried(self):
        """No model and no tried produces no-data heading."""
        found = {
            "model": None,
            "caught": 0,
            "tried": 0,
            "enough": False,
            "unreadable": 0,
        }
        assert section(found) == "## Local reviewer\n\n- No data yet\n"
