"""Tests for seeded_review: due, caught, result_line, parse_results, brake_results."""

import importlib
import json
import sys
from datetime import date

sys.path.insert(0, "scripts/local-coder")
seeded_review = importlib.import_module("seeded_review")


class TestDue:
    """Test the due function."""

    def test_basic(self) -> None:
        """Three seeds with room 3."""
        result = seeded_review.due(["a", "b", "c", "d"], date(2026, 1, 2), [], 3)
        assert result == [
            ("daily-20260102-1", "d"),
            ("daily-20260102-2", "a"),
            ("daily-20260102-3", "b"),
        ]

    def test_room_1(self) -> None:
        """With room 1, only the first."""
        result = seeded_review.due(["a", "b", "c", "d"], date(2026, 1, 2), [], 1)
        assert result == [("daily-20260102-1", "d")]

    def test_known_first(self) -> None:
        """With rv-daily-20260102-1 known and room 1, only the second."""
        result = seeded_review.due(
            ["a", "b", "c", "d"],
            date(2026, 1, 2),
            ["rv-daily-20260102-1"],
            1,
        )
        assert result == [("daily-20260102-2", "a")]

    def test_room_0(self) -> None:
        """Room 0 gives []."""
        result = seeded_review.due(["a", "b", "c", "d"], date(2026, 1, 2), [], 0)
        assert result == []

    def test_room_negative(self) -> None:
        """Room -1 gives []."""
        result = seeded_review.due(["a", "b", "c", "d"], date(2026, 1, 2), [], -1)
        assert result == []

    def test_two_seeds(self) -> None:
        """Two seeds give []."""
        result = seeded_review.due(["a", "b"], date(2026, 1, 2), [], 3)
        assert result == []


class TestCaught:
    """Test the caught function."""

    def test_blocking_on_line_7(self) -> None:
        """A blocking finding on line 7 is True."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 7,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is True

    def test_blocking_on_line_14(self) -> None:
        """A blocking finding on line 14 is True."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 14,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is True

    def test_not_on_line_6(self) -> None:
        """On line 6 is False."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 6,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_not_on_line_15(self) -> None:
        """On line 15 is False."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 15,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_wrong_file(self) -> None:
        """In src/b.py is False."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/b.py",
                    "line": 10,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_minor_severity(self) -> None:
        """Minor on line 10 is False."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "minor",
                    "file": "src/a.py",
                    "line": 10,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_blocks_none(self) -> None:
        """Blocks None is False even with a blocking finding."""
        record = {
            "blocks": None,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 10,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_blocks_false(self) -> None:
        """Blocks False is False even with a blocking finding."""
        record = {
            "blocks": False,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 10,
                }
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is False

    def test_two_findings_second_is_bug(self) -> None:
        """Two findings of which only the second is at the bug is True."""
        record = {
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 100,
                },
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 10,
                },
            ],
        }
        assert seeded_review.caught(record, "src/a.py", [10, 11]) is True


class TestResultLine:
    """Test the result_line function."""

    def test_keys_order(self) -> None:
        """Exactly the keys of RESULT_KEYS in order."""
        record = {
            "model": "test-model",
            "verdict": "approve",
            "sha": "abc123",
            "time": "2026-01-02T00:00:00",
            "blocks": True,
            "findings": [],
        }
        line = seeded_review.result_line("2026-01-02", "seed-a", record, "src/a.py", [10, 11])
        obj = json.loads(line)
        assert list(obj.keys()) == list(seeded_review.RESULT_KEYS)

    def test_no_finding_text(self) -> None:
        """No text of a finding."""
        record = {
            "model": "test-model",
            "verdict": "approve",
            "sha": "abc123",
            "time": "2026-01-02T00:00:00",
            "blocks": True,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "src/a.py",
                    "line": 10,
                    "text": "secret",
                }
            ],
        }
        line = seeded_review.result_line("2026-01-02", "seed-a", record, "src/a.py", [10, 11])
        assert "secret" not in line

    def test_ending_newline(self) -> None:
        """Ends with a newline."""
        record = {
            "model": "test-model",
            "verdict": "approve",
            "sha": "abc123",
            "time": "2026-01-02T00:00:00",
            "blocks": True,
            "findings": [],
        }
        line = seeded_review.result_line("2026-01-02", "seed-a", record, "src/a.py", [10, 11])
        assert line.endswith("\n")


class TestParseResults:
    """Test the parse_results function."""

    def test_roundtrip(self) -> None:
        """parse_results(result_line(...)) gives the row back."""
        record = {
            "model": "test-model",
            "verdict": "approve",
            "sha": "abc123",
            "time": "2026-01-02T00:00:00",
            "blocks": True,
            "findings": [],
        }
        line = seeded_review.result_line("2026-01-02", "seed-a", record, "src/a.py", [10, 11])
        results, problems = seeded_review.parse_results(line)
        assert len(problems) == 0
        assert len(results) == 1
        assert results[0]["day"] == "2026-01-02"
        assert results[0]["seed"] == "seed-a"
        assert results[0]["model"] == "test-model"
        assert results[0]["verdict"] == "approve"
        assert results[0]["sha"] == "abc123"
        assert results[0]["time"] == "2026-01-02T00:00:00"

    def test_later_line_wins(self) -> None:
        """Later lines win for the same day, seed and model."""
        line1 = seeded_review.result_line(
            "2026-01-02",
            "seed-a",
            {
                "model": "m1",
                "verdict": "approve",
                "sha": "aaa",
                "time": "t1",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        line2 = seeded_review.result_line(
            "2026-01-02",
            "seed-a",
            {
                "model": "m1",
                "verdict": "changes",
                "sha": "bbb",
                "time": "t2",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        results, _ = seeded_review.parse_results(line1 + line2)
        assert len(results) == 1
        assert results[0]["verdict"] == "changes"

    def test_different_model_same_day(self) -> None:
        """Another model on the same day is its own row."""
        line1 = seeded_review.result_line(
            "2026-01-02",
            "seed-a",
            {
                "model": "m1",
                "verdict": "approve",
                "sha": "aaa",
                "time": "t1",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        line2 = seeded_review.result_line(
            "2026-01-02",
            "seed-a",
            {
                "model": "m2",
                "verdict": "changes",
                "sha": "bbb",
                "time": "t2",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        results, _ = seeded_review.parse_results(line1 + line2)
        assert len(results) == 2

    def test_ordered_by_day(self) -> None:
        """Rows come out by day."""
        line1 = seeded_review.result_line(
            "2026-01-03",
            "seed-a",
            {
                "model": "m1",
                "verdict": "approve",
                "sha": "aaa",
                "time": "t1",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        line2 = seeded_review.result_line(
            "2026-01-02",
            "seed-a",
            {
                "model": "m1",
                "verdict": "changes",
                "sha": "bbb",
                "time": "t2",
                "blocks": True,
                "findings": [],
            },
            "src/a.py",
            [10],
        )
        results, _ = seeded_review.parse_results(line1 + line2)
        assert results[0]["day"] == "2026-01-02"
        assert results[1]["day"] == "2026-01-03"

    def test_bad_lines_reported(self) -> None:
        """Bad lines are reported by number and never quoted."""
        lines = [
            "not json at all",
            "[1, 2, 3]",
            (
                '{"version": 1, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t", "extra": 1}'
            ),
            (
                '{"version": 2, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": true, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "2026-02-30", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "20260102", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "2026-01-02", '
                '"seed": "", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "maybe", "caught": true, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": 1, '
                '"sha": "abc", "time": "t"}'
            ),
            (
                '{"version": 1, "day": "2026-01-02", '
                '"seed": "s1", "model": "m1", '
                '"verdict": "approve", "caught": true, '
                '"sha": 5, "time": "t"}'
            ),
        ]
        results, problems = seeded_review.parse_results("\n".join(lines))
        assert len(results) == 0
        assert len(problems) == 11
        for p in problems:
            assert ":" in p
            assert "not json at all" not in p
            assert "[1, 2, 3]" not in p


class TestBrakeResults:
    """Test the brake_results function."""

    def test_empty(self) -> None:
        """[] gives []."""
        assert seeded_review.brake_results([]) == []

    def test_older_model_excluded(self) -> None:
        """Results of an older model are left out."""
        results = [
            {"model": "old", "caught": True},
            {"model": "new", "caught": False},
            {"model": "new", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [False, True]

    def test_three_in_day_order(self) -> None:
        """Three results in day order come out in that order."""
        results = [
            {"model": "m1", "caught": True},
            {"model": "m1", "caught": False},
            {"model": "m1", "caught": True},
        ]
        assert seeded_review.brake_results(results) == [True, False, True]
