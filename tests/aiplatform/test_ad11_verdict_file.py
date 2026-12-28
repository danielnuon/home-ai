"""Tests that links and invalid files cannot authorize an Atlas change.

Synthetic tests for integrator._review_snapshot. Two approved rows (plain-7 and
atlas-check) with a valid as_is reviewer codex line on the exact SHA. Verifies
that missing files, symlinks, hard links, directories, invalid UTF-8 bytes, and
duplicate verdict fields all withhold the Atlas task while ordinary tasks pass.
"""

import json
from pathlib import Path

from tests.aiplatform.test_ad11_verdict_binding import (
    VALID_SHA,
    _make_row,
    _write_status,
    integrator,
)


def _write_verdicts(path: Path, lines: list[str]) -> None:
    """Write a frontier-reviews.jsonl file."""
    path.write_text("\n".join(lines))


def _make_rows() -> list[dict]:
    """Return two approved rows: one ordinary, one atlas-directed."""
    return [
        _make_row("plain-7"),
        _make_row("atlas-check", sha=VALID_SHA, from_atlas=True),
    ]


def _verdict_lines() -> list[str]:
    """Return the valid frontier-reviews.jsonl lines for both rows."""
    return [
        json.dumps(
            {
                "id": "atlas-check",
                "verdict": "as_is",
                "sha": VALID_SHA,
                "reviewer": "codex",
            }
        ),
    ]


class TestVerdictFileEdgeCases:
    """Edge cases for the frontier-reviews.jsonl file beside status.json."""

    def test_both_rows_pass_with_valid_verdict_file(self, tmp_path: Path) -> None:
        """A regular frontier-reviews.jsonl beside status.json allows both rows."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        _write_verdicts(status_path.with_name("frontier-reviews.jsonl"), _verdict_lines())
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}

    def test_missing_verdict_file_withholds_atlas(self, tmp_path: Path) -> None:
        """A missing frontier-reviews.jsonl yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_symlink_to_same_text_withholds_atlas(self, tmp_path: Path) -> None:
        """A symlink to the same text yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        # Write valid content to a different ordinary file
        other = tmp_path / "other.jsonl"
        _write_verdicts(other, _verdict_lines())
        # Make frontier-reviews.jsonl a symlink to that other file
        verdict_path.unlink(missing_ok=True)
        verdict_path.symlink_to(other)
        # Confirm both read_bytes agree
        assert verdict_path.read_bytes() == other.read_bytes()
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_hard_link_with_second_name_withholds_atlas(self, tmp_path: Path) -> None:
        """A hard link with a second name yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        # Create the verdict file
        _write_verdicts(verdict_path, _verdict_lines())
        # Create a hard link with a second name
        hard_link = tmp_path / "hardlink-reviews.jsonl"
        hard_link.hardlink_to(verdict_path)
        # Keep both names present and assert link count
        assert verdict_path.stat().st_nlink == 2
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_directory_in_place_withholds_atlas(self, tmp_path: Path) -> None:
        """A directory in place of frontier-reviews.jsonl yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        verdict_path.unlink(missing_ok=True)
        verdict_path.mkdir()
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_invalid_utf8_byte_withholds_atlas(self, tmp_path: Path) -> None:
        """A file with an invalid UTF-8 byte appended yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        # One valid approving JSON record followed by newline, then 0xff on a separate line
        valid_line = "\n".join(_verdict_lines()) + "\n\xff"
        verdict_path.write_bytes(valid_line.encode("utf-8", errors="surrogateescape"))
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_duplicate_verdict_field_withholds_atlas(self, tmp_path: Path) -> None:
        """A JSON line with verdict duplicated as fix then as_is yields only plain-7."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        # Start from _verdict_lines()[0], replace the first '{' with '{"verdict":"fix",'
        original = _verdict_lines()[0]
        duplicate_line = original.replace("{", '{"verdict":"fix",', 1)
        # Assert exactly two occurrences of '"verdict"'
        assert duplicate_line.count('"verdict"') == 2
        # json.loads would yield 'as_is' (last value wins)
        assert json.loads(duplicate_line)["verdict"] == "as_is"
        _write_verdicts(verdict_path, [duplicate_line])
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}
