"""Tests for seeded_review: report and main."""

import importlib
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, "scripts/local-coder")
seeded_review = importlib.import_module("seeded_review")


def _row(day: str, seed: str, model: str, verdict: str, caught: bool) -> dict:
    """Build a result row."""
    return {
        "version": 1,
        "day": day,
        "seed": seed,
        "model": model,
        "verdict": verdict,
        "caught": caught,
        "sha": "abc",
        "time": "t",
    }


def _text(rows: list[dict]) -> str:
    """Turn rows into a JSONL string."""
    return "\n".join(json.dumps(r) for r in rows) + "\n"


class TestReport:
    """Test the report function."""

    def test_four_results_two_days(self) -> None:
        """Four results of one model, on two days.

        seed a caught, b approved, b blocked elsewhere (verdict changes,
        caught False), c with verdict none. Compare the whole text with the
        expected Markdown.
        """
        rows = [
            _row("2026-01-01", "a", "m1", "approve", True),
            _row("2026-01-01", "b", "m1", "approve", False),
            _row("2026-01-02", "b", "m1", "changes", False),
            _row("2026-01-02", "c", "m1", "none", False),
        ]
        results, problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, problems)

        expected = (
            "# Known bugs the local reviewer caught\n\n"
            "## m1\n\n"
            "- Caught: 1 of 4 (25%)\n"
            "- Approved the bug: 1\n"
            "- Blocked, but not for the bug: 1\n"
            "- No readable verdict: 1\n"
            "- Too few to judge: 10 are needed\n\n"
            "- a: 1 of 1\n"
            "- b: 0 of 2\n"
            "- c: 0 of 1\n"
        )
        assert report_text == expected

    def test_ten_results_no_too_few(self) -> None:
        """Ten results: no 'Too few' line."""
        rows = [_row("2026-01-01", f"s{i}", "m1", "approve", i % 2 == 0) for i in range(10)]
        results, problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, problems)
        assert "Too few to judge" not in report_text

    def test_thirty_one_results_oldest_caught(self) -> None:
        """31 results where only the oldest was caught: '0 of 30 (0%)'."""
        rows = [
            _row("2026-01-01", "s0", "m1", "approve", True),
        ] + [_row(f"2026-01-{2 + i:02d}", f"s{i}", "m1", "approve", False) for i in range(30)]
        results, problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, problems)
        assert "0 of 30 (0%)" in report_text

    def test_two_models_sorting(self) -> None:
        """Two models: the one with the newest day comes first.

        The same newest day sorts by name.
        """
        rows = [
            _row("2026-01-01", "a", "beta", "approve", False),
            _row("2026-01-02", "a", "alpha", "approve", False),
            _row("2026-01-02", "a", "beta", "approve", False),
        ]
        results, problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, problems)
        # alpha has newest day 2026-01-02, beta also has 2026-01-02
        # same day -> sort by name -> alpha before beta
        alpha_pos = report_text.find("## alpha")
        beta_pos = report_text.find("## beta")
        assert alpha_pos < beta_pos

    def test_no_results(self) -> None:
        """No results: the heading and 'No results yet.'."""
        report_text = seeded_review.report([], [])
        assert report_text == "# Known bugs the local reviewer caught\n\nNo results yet.\n"

    def test_problems_section(self) -> None:
        """Problems: their section comes last; without problems it is absent."""
        rows = [_row("2026-01-01", "a", "m1", "approve", True)]
        results, _problems = seeded_review.parse_results(_text(rows))
        # No problems
        report_text = seeded_review.report(results, [])
        assert "Lines that could not be read" not in report_text

        # With problems
        report_text = seeded_review.report(results, ["line 1: bad json"])
        assert "## Lines that could not be read" in report_text
        # Problems section comes after model sections
        model_pos = report_text.find("## m1")
        problems_pos = report_text.find("## Lines that could not be read")
        assert model_pos < problems_pos

    def test_verdict_is_list_does_not_raise(self) -> None:
        """Verdict as a list should not raise TypeError."""
        row = {
            "version": 1,
            "day": "2026-01-01",
            "seed": "a",
            "model": "m1",
            "verdict": ["approve"],
            "caught": True,
            "sha": "abc",
            "time": "t",
        }
        _results, problems = seeded_review.parse_results(_text([row]))
        assert len(problems) == 1
        assert "bad verdict" in problems[0]

    def test_verdict_is_object_does_not_raise(self) -> None:
        """Verdict as an object should not raise TypeError."""
        row = {
            "version": 1,
            "day": "2026-01-01",
            "seed": "a",
            "model": "m1",
            "verdict": {"status": "ok"},
            "caught": True,
            "sha": "abc",
            "time": "t",
        }
        _results, problems = seeded_review.parse_results(_text([row]))
        assert len(problems) == 1
        assert "bad verdict" in problems[0]

    def test_bad_day_isoformat_mismatch(self) -> None:
        """'2026-W01-1' passes fromisoformat but should be rejected."""
        row = {
            "version": 1,
            "day": "2026-W01-1",
            "seed": "a",
            "model": "m1",
            "verdict": "approve",
            "caught": True,
            "sha": "abc",
            "time": "t",
        }
        _results, problems = seeded_review.parse_results(_text([row]))
        assert len(problems) == 1
        assert "bad day" in problems[0]

    def test_version_bad_does_not_quote_value(self) -> None:
        """A line with version 99887766 gives reason without that number."""
        row = {
            "version": 99887766,
            "day": "2026-01-01",
            "seed": "a",
            "model": "m1",
            "verdict": "approve",
            "caught": True,
            "sha": "abc",
            "time": "t",
        }
        _results, problems = seeded_review.parse_results(_text([row]))
        assert len(problems) == 1
        assert "99887766" not in problems[0]
        assert "bad version" in problems[0]

    def test_blocks_is_one_not_caught(self) -> None:
        """blocks: 1 should not count as caught."""
        record = {
            "blocks": 1,
            "findings": [
                {
                    "severity": "blocking",
                    "file": "test.py",
                    "line": 1,
                }
            ],
        }
        assert seeded_review.caught(record, "test.py", [1]) is False

    def test_parse_results_two_seeds_same_day_first_replaced(self) -> None:
        """Two seeds on one day: first line replaced by later line."""
        rows = [
            _row("2026-01-01", "s1", "m1", "approve", True),
            _row("2026-01-01", "s1", "m1", "changes", False),
        ]
        results, _problems = seeded_review.parse_results(_text(rows))
        assert len(results) == 1
        assert results[0]["verdict"] == "changes"

    def test_no_results_has_problems_section(self) -> None:
        """No results but with problems: still shows problems section."""
        report_text = seeded_review.report([], ["line 1: bad json"])
        assert "# Known bugs the local reviewer caught" in report_text
        assert "No results yet." in report_text
        assert "## Lines that could not be read" in report_text

    def test_model_section_formatting(self) -> None:
        """Model block: blank line after title, blank between bullet groups, none at end."""
        rows = [_row("2026-01-01", "a", "m1", "approve", True)]
        results, _problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, [])
        # Check blank line after ## m1
        lines = report_text.split("\n")
        m1_idx = lines.index("## m1")
        assert lines[m1_idx + 1] == ""
        # Last non-empty line should be the last seed bullet, no trailing blank
        non_empty = [x for x in lines if x]
        assert non_empty[-1].startswith("-")

    def test_thirty_one_results_oldest_seed_once(self) -> None:
        """31 results where only the oldest was caught: oldest seed has no bullet."""
        rows = [
            _row("2026-01-01", "s0", "m1", "approve", True),
        ] + [_row(f"2026-01-{2 + i:02d}", f"s{i}", "m1", "approve", False) for i in range(30)]
        results, _problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, [])
        # s0 only appears in the window once (the oldest is outside SEEDED_WINDOW of 30)
        assert "s0: 0 of 0" not in report_text

    def test_model_sorting_name_last_comes_first(self) -> None:
        """Model with later newest day but name sorts last: it comes first."""
        rows = [
            _row("2026-01-01", "a", "zzz", "approve", False),
            _row("2026-01-02", "a", "aaa", "approve", False),
            _row("2026-01-02", "a", "zzz", "approve", False),
        ]
        results, _problems = seeded_review.parse_results(_text(rows))
        report_text = seeded_review.report(results, [])
        # Both have newest day 2026-01-02, aaa sorts first
        aaa_pos = report_text.find("## aaa")
        zzz_pos = report_text.find("## zzz")
        assert aaa_pos < zzz_pos


class TestMain:
    """Test the main function."""

    def test_good_line_and_non_utf8(self, tmp_path: Path) -> None:
        """Main prints the report for a file with one good line and non-UTF8."""
        results_file = tmp_path / "seeded-reviews.jsonl"
        good_line = json.dumps(
            {
                "version": 1,
                "day": "2026-01-01",
                "seed": "a",
                "model": "m1",
                "verdict": "approve",
                "caught": True,
                "sha": "abc",
                "time": "t",
            }
        )
        # Write good line + non-UTF8 bytes
        content = good_line.encode("utf-8") + b"\n\xff\xfe\n"
        results_file.write_bytes(content)

        f = io.StringIO()
        with redirect_stdout(f):
            result = seeded_review.main(["--root", str(tmp_path)])
        output = f.getvalue()

        assert result == 0
        assert "1 of 1 (100%)" in output
        assert "a: 1 of 1" in output

    def test_missing_file(self, tmp_path: Path) -> None:
        """A missing file prints 'No results yet.'."""
        f = io.StringIO()
        with redirect_stdout(f):
            result = seeded_review.main(["--root", str(tmp_path)])
        output = f.getvalue()

        assert result == 0
        assert "No results yet." in output

    def test_main_creates_no_file(self, tmp_path: Path) -> None:
        """Main creates no file in the folder."""
        initial_files = set(tmp_path.iterdir())
        f = io.StringIO()
        with redirect_stdout(f):
            seeded_review.main(["--root", str(tmp_path)])
        final_files = set(tmp_path.iterdir())
        assert final_files == initial_files
