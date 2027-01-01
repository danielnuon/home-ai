"""Tests for sha-based conflicting counts in reviewer_rate.

Uses synthetic json.dumps records with distinct sha fields per line.
"""

import datetime
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

from reviewer_rate import figures


def _record(
    day: str,
    seed: str,
    model: str,
    caught: bool,
    sha: str | None = "abc123",
) -> str:
    return json.dumps(
        {
            "version": 1,
            "day": day,
            "seed": seed,
            "model": model,
            "verdict": "changes",
            "caught": caught,
            "sha": sha,
            "time": "2025-01-01T00:00:00",
        }
    )


def _make_text(records: list[str]) -> str:
    return "\n".join(records) + "\n"


class TestShaConflictSameOutcomesDifferentCommits:
    """Test sha conflict when caught values match but sha differs."""

    def test_sha_conflict_first_order(self) -> None:
        """Same (day, seed, caught) but different sha triggers conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, "def456"),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1

    def test_sha_conflict_second_order(self) -> None:
        """Same (day, seed, caught) but different sha in reverse order."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "def456"),
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestShaConflictThirdRepeat:
    """Test that a third repeat with sha conflict still adds 1."""

    def test_three_repeats_sha_conflict(self) -> None:
        """Same (day, seed) with two shas repeated adds 1 conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, "def456"),
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestNoneVsTextSha:
    """Test sha conflict when one row has None sha and another has text."""

    def test_none_vs_text_sha_conflict(self) -> None:
        """None sha versus text sha triggers conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, None),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 0
        assert result["tried"] == 0
        assert result["enough"] is False
        assert result["unreadable"] == 1


class TestUnchangedCopiesNoConflict:
    """Test that identical copies produce no conflict."""

    def test_identical_copies_no_sha_conflict(self) -> None:
        """Same (day, seed, caught, sha) repeated counts once, no conflict."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 3))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["enough"] is False
        assert result["unreadable"] == 0


class TestCutoffDayControl:
    """Test that cutoff date excludes sha conflicts on/after end."""

    def test_cutoff_excludes_sha_conflict(self) -> None:
        """Sha conflict on the end date is excluded; only pre-end rows count."""
        rows = [
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-01", "seedA", "modelX", True, "abc123"),
            _record("2025-01-02", "seedB", "modelX", True, "abc123"),
            _record("2025-01-02", "seedB", "modelX", True, "def456"),
        ]
        text = _make_text(rows)
        result = figures(text, datetime.date(2025, 1, 2))
        assert result is not None
        assert result["model"] == "modelX"
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["enough"] is False
        assert result["unreadable"] == 0
