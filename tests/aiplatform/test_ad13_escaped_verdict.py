"""Reject escaped and repeated identifiers in damaged verdicts (ad13).

Uses ex._write_status, ex._make_rows, ex._verdict_lines and ex.integrator._review_snapshot
under tmp_path only.  plain-7 always passes; atlas-check and separate are withheld by
damaged frontier lines.
"""

from pathlib import Path

from tests.aiplatform import test_ad11_verdict_file as ex


def _write_verdicts(path: Path, lines: list[str]) -> None:
    """Write a frontier-reviews.jsonl file."""
    path.write_text("\n".join(lines))


class TestEscapedVerdict:
    """Escaped and repeated identifiers in frontier-reviews.jsonl."""

    def test_truncated_json(self, tmp_path: Path) -> None:
        """Truncated JSON with unicode escapes withholds atlas-check."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        # Valid approval for atlas-check
        lines = ex._verdict_lines()
        # Damaged truncated line: raw r-string, no Python pre-decoding
        damaged = r'{"\u0069d":"atl\u0061s-check","verdict":"fix"'
        _write_verdicts(verdict_path, [*lines, damaged])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7"}
        # Now add a fresh valid approval line on its own
        _write_verdicts(verdict_path, [*lines, damaged, *lines])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7", "atlas-check"}

    def test_duplicate_id(self, tmp_path: Path) -> None:
        """Duplicate id in one line withdraws BOTH atlas-check and separate."""
        status_path = tmp_path / "status.json"
        rows = ex._make_rows()
        rows.append(ex._make_row("separate", sha=ex.VALID_SHA, from_atlas=True))
        ex._write_status(status_path, rows)
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        # Damaged line with duplicate id
        damaged = r'{"id":"atlas-check","id":"separate","verdict":"fix"}'
        # Set valid_atlas and valid_separate BEFORE writing the damaged row
        valid_atlas = lines[0]
        valid_separate = valid_atlas.replace("atlas-check", "separate")
        # First test that both are present plus plain-7 with [valid_atlas, valid_separate]
        _write_verdicts(verdict_path, [valid_atlas, valid_separate])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7", "atlas-check", "separate"}
        # Then for [valid_atlas, valid_separate, damaged] require only plain-7
        _write_verdicts(verdict_path, [valid_atlas, valid_separate, damaged])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7"}
        # For [valid_atlas, valid_separate, damaged, valid_separate] require exactly plain-7 and separate
        _write_verdicts(verdict_path, [valid_atlas, valid_separate, damaged, valid_separate])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7", "separate"}
        # For [valid_atlas, valid_separate, damaged, valid_atlas] require exactly plain-7 and atlas-check
        _write_verdicts(verdict_path, [valid_atlas, valid_separate, damaged, valid_atlas])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7", "atlas-check"}

    def test_escaped_hyphen_in_id(self, tmp_path: Path) -> None:
        """Escaped hyphen in id is invalid and withholds atlas-check."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        # Damaged line with \u002d (escaped hyphen) in id
        damaged = r'{"id":"atlas\u002dcheck","verdict":false}'
        _write_verdicts(verdict_path, [*lines, damaged])
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7"}
        # Restore with valid approval
        _write_verdicts(verdict_path, lines)
        result = ex.integrator._review_snapshot(status_path)
        assert {t.id for t in result} == {"plain-7", "atlas-check"}
