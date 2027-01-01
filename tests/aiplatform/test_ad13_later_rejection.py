"""Tests that a damaged rejection must withdraw an earlier Atlas approval.

Synthetic tests for integrator._review_snapshot. Verifies that extra keys,
invalid short SHAs, and truncated JSON lines in frontier-reviews.jsonl
withhold the Atlas-directed task while ordinary tasks pass. After appending
a new valid verdict on a new line, both tasks are allowed again.
"""

import json
from pathlib import Path

import tests.aiplatform.test_ad11_verdict_file as ex


class TestLaterRejection:
    """Extra keys, bad SHAs, and truncated JSON must reject the Atlas task."""

    def test_extra_key_withholds_atlas(self, tmp_path: Path) -> None:
        """An unexpected extra key in the verdict line withholds atlas-check."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        # Append a verdict line with an unexpected extra key
        bad_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "fix",
                "sha": ex.VALID_SHA,
                "reviewer": "codex",
                "extra_key": "unexpected",
            }
        )
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_extra_key_fix_allows_both(self, tmp_path: Path) -> None:
        """Appending a new valid verdict on a new line allows both tasks again."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        bad_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "fix",
                "sha": ex.VALID_SHA,
                "reviewer": "codex",
                "extra_key": "unexpected",
            }
        )
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        # Append a new valid verdict on a new line
        valid_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "as_is",
                "sha": ex.VALID_SHA,
                "reviewer": "codex",
            }
        )
        lines.append(valid_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}

    def test_short_sha_withholds_atlas(self, tmp_path: Path) -> None:
        """An invalid short SHA in the verdict line withholds atlas-check."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        # Append a verdict line with an invalid short SHA
        bad_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "fix",
                "sha": "abc123",
                "reviewer": "codex",
            }
        )
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_short_sha_fix_allows_both(self, tmp_path: Path) -> None:
        """Appending a new valid verdict on a new line allows both tasks again."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        bad_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "fix",
                "sha": "abc123",
                "reviewer": "codex",
            }
        )
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        # Append a new valid verdict on a new line
        valid_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "as_is",
                "sha": ex.VALID_SHA,
                "reviewer": "codex",
            }
        )
        lines.append(valid_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}

    def test_truncated_json_withholds_atlas(self, tmp_path: Path) -> None:
        """A truncated JSON line for atlas-check without a closing brace withholds it."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        # Append a truncated JSON line clearly naming atlas-check
        bad_line = '{"id": "atlas-check", "verdict": "fix", "sha": "'
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7"}

    def test_truncated_json_fix_allows_both(self, tmp_path: Path) -> None:
        """Appending a new valid verdict on a new line allows both tasks again."""
        status_path = tmp_path / "status.json"
        ex._write_status(status_path, ex._make_rows())
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        lines = ex._verdict_lines()
        bad_line = '{"id": "atlas-check", "verdict": "fix", "sha": "'
        lines.append(bad_line)
        verdict_path.write_text("\n".join(lines))
        # Append a new valid verdict on a new line
        valid_line = json.dumps(
            {
                "id": "atlas-check",
                "verdict": "as_is",
                "sha": ex.VALID_SHA,
                "reviewer": "codex",
            }
        )
        lines.append(valid_line)
        verdict_path.write_text("\n".join(lines))
        result = ex.integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}
