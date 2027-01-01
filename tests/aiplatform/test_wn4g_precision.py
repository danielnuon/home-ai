"""Precision tests for reviewer_rate and weekly_numbers using real counts and functions.

Tests edge cases in catch rates, wall summaries, totals windows, write formatting,
and NaN rejection in JSON serialization.
"""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import main_heal
import merge_policy
import metrics_report
import reviewer_rate
import weekly_numbers

END = datetime(2026, 1, 12, tzinfo=UTC)
DAY = timedelta(days=1)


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


def _attempt(ago: timedelta, result: str = "review", **more: Any) -> dict[str, Any]:
    """One attempt at a given offset before END."""
    row = {"time": (END - ago).isoformat(), "result": result, "wall_s": 120, "persona": "coder"}
    return row | {"tokens_in": 10, "tokens_out": 5} | more


def _sample(ago: timedelta, eligible: int = 0) -> dict[str, Any]:
    """One occupancy sample at a given offset before END."""
    return {
        "time": (END - ago).isoformat(),
        "running": 2,
        "ready": 4,
        "eligible": eligible,
    }


class TestReviewerRateCatchRate:
    """Tests for reviewer_rate.figures and section with catch-rate edge cases."""

    def test_one_attempted_one_caught_enough_false(self) -> None:
        """One attempted and one caught with enough=False shows rate and warning."""
        text = _make_text([_record("2026-01-10", "s1", "m1", True)])
        result = reviewer_rate.figures(text, END.date())
        assert result is not None
        assert result["caught"] == 1
        assert result["tried"] == 1
        assert result["enough"] is False
        sec = reviewer_rate.section(result)
        assert "- Known bugs caught: 1 of 1 (100%)" in sec
        assert "- Too few to judge yet" in sec

    def test_enough_at_exactly_seeded_min_samples(self) -> None:
        """At exactly SEEDED_MIN_SAMPLES figures.enough is True."""
        records = [
            _record(f"2026-01-{10 - i:02d}", f"s{i}", "m1", True)
            for i in range(merge_policy.SEEDED_MIN_SAMPLES)
        ]
        text = _make_text(records)
        result = reviewer_rate.figures(text, END.date())
        assert result is not None
        assert result["enough"] is True

    def test_unreadable_one_with_enough_true(self) -> None:
        """With enough samples and unreadable=1 the section shows the count."""
        lines = ["bad line"]
        lines += [
            _record(f"2026-01-{10 - i:02d}", f"s{i}", "m1", True)
            for i in range(merge_policy.SEEDED_MIN_SAMPLES)
        ]
        text = _make_text(lines)
        result = reviewer_rate.figures(text, END.date())
        assert result is not None
        assert result["enough"] is True
        assert result["unreadable"] == 1
        sec = reviewer_rate.section(result)
        assert "- Unreadable results: 1" in sec


class TestWeeklyNumbersPrecision:
    """Tests for weekly_numbers.numbers and page with precise figures."""

    def test_single_attempt_wall_101_and_weekly_occupancy(self) -> None:
        """One attempt with wall_s 101 and a sample 7 days before end gives 1.7 min."""
        attempts = [_attempt(DAY, wall_s=101)]
        samples = [_sample(DAY * 7)]
        closed: list[dict[str, Any]] = []
        figures = weekly_numbers.numbers(attempts, samples, closed, END)
        assert figures["wall"] is not None
        assert figures["wall"]["median_s"] == 101.0
        # 101 seconds = 1.683... minutes -> 1.7 at one decimal
        page = weekly_numbers.page(figures)
        assert "Median: 1.7 minutes" in page
        assert "95th percentile: 1.7 minutes" in page

    def test_occupancy_sample_exactly_seven_days_gives_yes(self) -> None:
        """A sample exactly 7 days before end means complete week."""
        attempts: list[dict[str, Any]] = [_attempt(DAY, wall_s=101)]
        samples = [_sample(DAY * 7)]
        closed: list[dict[str, Any]] = []
        figures = weekly_numbers.numbers(attempts, samples, closed, END)
        assert figures["occupancy"] is not None
        assert figures["occupancy"]["complete"] is True
        page = weekly_numbers.page(figures)
        assert "Whole week: yes" in page

    def test_100_percent_built_single_review(self) -> None:
        """A single successful review attempt gives 100% built."""
        attempts = [_attempt(DAY, result="review", wall_s=101)]
        samples: list[dict[str, Any]] = []
        closed: list[dict[str, Any]] = []
        figures = weekly_numbers.numbers(attempts, samples, closed, END)
        page = weekly_numbers.page(figures)
        assert "100%" in page

    def test_totals_before_with_seventeen_days_and_exclusion(self) -> None:
        """Attempt exactly 14 days before end is in totals_before; one a minute earlier is excluded."""
        # The week boundary is at END - 7 days = 2026-01-05
        # The before-week boundary is at END - 14 days = 2026-01-05 00:00:00
        # An attempt exactly 14 days before END is at 2026-01-05 00:00:00
        # which is exactly at the start of the before-week [start, end)
        attempt_14 = _attempt(timedelta(days=14), wall_s=101)
        # One minute earlier is 14 days and 1 minute before END
        attempt_14_minus = _attempt(timedelta(days=14, minutes=1), wall_s=101)
        attempts = [attempt_14, attempt_14_minus]
        figures = weekly_numbers.numbers(attempts, [], [], END)
        # The 14-day attempt is exactly at the boundary of the before-week
        # week_rows uses start <= time < end
        # before-week is [end - 14 days, end - 7 days)
        # attempt_14 is at end - 14 days which is the start, so it IS included
        # attempt_14_minus is at end - 14 days - 1 minute which is before start, so excluded
        assert figures["totals_before"]["attempts"] == 1


class TestWritePrecision:
    """Tests for weekly_numbers.write with exact formatting requirements."""

    def test_write_with_monday_has_prior_iso_week(self, tmp_path: Path) -> None:
        """Writing on a Monday gives the prior ISO week in the filename."""
        # Monday 2026-01-12 is a Monday
        monday = datetime(2026, 1, 12, 12, tzinfo=UTC)
        root = tmp_path / "q"
        root.mkdir()
        (root / main_heal.CLOSED).parent.mkdir(parents=True, exist_ok=True)
        day = "2026-01-11T10:00:00+00:00"
        rows: dict[str, dict[str, Any]] = {
            "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
            "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
            main_heal.CLOSED: {"closed": day, "state": "healed"},
        }
        for name, row in rows.items():
            (root / name).write_text(json.dumps(row) + "\n")

        assert weekly_numbers.write(root, monday) is True
        weekly_folder = root / weekly_numbers.FOLDER
        files = list(weekly_folder.iterdir())
        assert len(files) == 1
        fname = files[0].name
        # Monday 2026-01-12 -> end = 2026-01-12, Sunday before = 2026-01-11
        # ISO week of 2026-01-11 is 2026-W02
        assert fname == "2026-W02.json"

    def test_write_json_has_two_space_indent_and_one_trailing_newline(self, tmp_path: Path) -> None:
        """The JSON file uses indent=2 and has exactly one trailing newline."""
        root = tmp_path / "q"
        root.mkdir()
        (root / main_heal.CLOSED).parent.mkdir(parents=True, exist_ok=True)
        day = "2026-01-11T10:00:00+00:00"
        rows: dict[str, dict[str, Any]] = {
            "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
            "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
            main_heal.CLOSED: {"closed": day, "state": "healed"},
        }
        for name, row in rows.items():
            (root / name).write_text(json.dumps(row) + "\n")

        monday = datetime(2026, 1, 12, 12, tzinfo=UTC)
        assert weekly_numbers.write(root, monday) is True
        weekly_folder = root / weekly_numbers.FOLDER
        file = next(iter(weekly_folder.iterdir()))
        text = file.read_text()
        # Should be json.dumps with indent=2 plus one trailing newline
        figures = json.loads(text)
        expected = json.dumps(figures, indent=2) + "\n"
        assert text == expected

    def test_nan_in_numbers_raises_value_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """NaN values in figures raise ValueError and prevent writing."""
        root = tmp_path / "q"
        root.mkdir()
        (root / main_heal.CLOSED).parent.mkdir(parents=True, exist_ok=True)
        day = "2026-01-11T10:00:00+00:00"
        rows: dict[str, dict[str, Any]] = {
            "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
            "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
            main_heal.CLOSED: {"closed": day, "state": "healed"},
        }
        for name, row in rows.items():
            (root / name).write_text(json.dumps(row) + "\n")

        def patched_numbers(*args: Any, **kwargs: Any) -> dict[str, Any]:
            """Return normal figures plus a NaN field."""
            result = metrics_report.attempt_totals([])
            result["bad"] = float("nan")
            return result

        monday = datetime(2026, 1, 12, 12, tzinfo=UTC)
        monkeypatch.setattr(weekly_numbers, "numbers", patched_numbers)

        with pytest.raises(ValueError):
            weekly_numbers.write(root, monday)

        # No JSON file should be written
        weekly_folder = root / weekly_numbers.FOLDER
        assert not weekly_folder.exists() or len(list(weekly_folder.iterdir())) == 0

    def test_nan_no_published_report_or_completion(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When NaN is rejected, neither the page nor the JSON is published."""
        root = tmp_path / "q"
        root.mkdir()
        (root / main_heal.CLOSED).parent.mkdir(parents=True, exist_ok=True)
        day = "2026-01-11T10:00:00+00:00"
        rows: dict[str, dict[str, Any]] = {
            "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
            "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
            main_heal.CLOSED: {"closed": day, "state": "healed"},
        }
        for name, row in rows.items():
            (root / name).write_text(json.dumps(row) + "\n")

        def patched_numbers(*args: Any, **kwargs: Any) -> dict[str, Any]:
            """Return normal figures plus a NaN field."""
            result = metrics_report.attempt_totals([])
            result["bad"] = float("nan")
            return result

        monday = datetime(2026, 1, 12, 12, tzinfo=UTC)
        monkeypatch.setattr(weekly_numbers, "numbers", patched_numbers)

        with pytest.raises(ValueError):
            weekly_numbers.write(root, monday)

        # The page should not exist
        page_path = root / weekly_numbers.PAGE
        assert not page_path.exists()

        # No JSON file should be written
        weekly_folder = root / weekly_numbers.FOLDER
        assert not weekly_folder.exists() or len(list(weekly_folder.iterdir())) == 0
