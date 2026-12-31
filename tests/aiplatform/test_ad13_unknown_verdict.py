"""Withhold Atlas authority after an unidentified damaged record.

Parameterized tests for frontier-reviews.jsonl with various malformed lines.
"""

import json
from pathlib import Path

import pytest

import tests.aiplatform.test_ad11_verdict_file as ex


def _write_verdicts(tmp_path: Path, lines: list[str]) -> None:
    """Write a frontier-reviews.jsonl file."""
    tmp_path.joinpath("frontier-reviews.jsonl").write_text("\n".join(lines))


class TestUnknownVerdict:
    """Damaged frontier lines withhold atlas-check but keep plain-7."""

    @pytest.mark.parametrize(
        "damaged",
        [
            '{"id":"atl',
            "truncated record",
            "{}",
            "[]",
            json.dumps({"reviewer": "codex"}),
        ],
    )
    def test_damaged_withholds(self, tmp_path: Path, damaged: str) -> None:
        """Damaged frontier line with atlas-check withheld."""
        ex._write_status(tmp_path / "status.json", ex._make_rows())
        _write_verdicts(tmp_path, [*ex._verdict_lines(), damaged])
        result = ex.integrator._review_snapshot(tmp_path / "status.json")
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    @pytest.mark.parametrize(
        "damaged",
        [
            '{"id":"atl',
            "truncated record",
            "{}",
            "[]",
            json.dumps({"reviewer": "codex"}),
        ],
    )
    def test_repair_after_damaged(self, tmp_path: Path, damaged: str) -> None:
        """Appending valid approval after damaged line restores atlas-check."""
        ex._write_status(tmp_path / "status.json", ex._make_rows())
        _write_verdicts(tmp_path, [*ex._verdict_lines(), damaged, *ex._verdict_lines()])
        result = ex.integrator._review_snapshot(tmp_path / "status.json")
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}


class TestWhitespaceOnly:
    """Whitespace-only frontier file keeps atlas-check."""

    def test_whitespace_keeps_atlas(self, tmp_path: Path) -> None:
        """Only whitespace and empty lines keeps atlas-check."""
        ex._write_status(tmp_path / "status.json", ex._make_rows())
        _write_verdicts(tmp_path, [*ex._verdict_lines(), "", "", "   ", "", ""])
        result = ex.integrator._review_snapshot(tmp_path / "status.json")
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}
        _write_verdicts(tmp_path, ["", "", "   ", "", ""])
        result = ex.integrator._review_snapshot(tmp_path / "status.json")
        ids = {t.id for t in result}
        assert ids == {"plain-7"}
