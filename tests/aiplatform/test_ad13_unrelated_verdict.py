"""Tests that a damaged record about a different task does not remove a good review.

Synthetic tests for integrator._review_snapshot. Two approved rows (plain-7 and
atlas-check) with a valid as_is reviewer codex line on the exact SHA. After
approval of atlas-check a malformed later line naming atlas-check-other with
an invalid digest, a truncated line for an unrelated task, and blanks are
appended.  The integrator must return both plain-7 and atlas-check with neither
task mutated.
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


class TestUnrelatedVerdictDamage:
    """A damaged record about a different task does not remove a good review."""

    def test_malformed_other_line_does_not_withhold_approved(self, tmp_path: Path) -> None:
        """A malformed line for atlas-check-other with an invalid digest does not block atlas-check."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        # Valid line for atlas-check, then a malformed line for atlas-check-other
        # with an invalid digest (too short), then a truncated line, then blanks.
        valid_line = _verdict_lines()[0]
        malformed_other = json.dumps(
            {
                "id": "atlas-check-other",
                "verdict": "fix",
                "sha": "abc",  # invalid digest: too short
                "reviewer": "codex",
            }
        )
        truncated_line = '{"id": "unrelated-task", "verdict": "fix"'  # truncated JSON
        lines = [valid_line, malformed_other, truncated_line, "", ""]
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        _write_verdicts(verdict_path, lines)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}

    def test_truncated_line_among_good_lines_preserves_approved(self, tmp_path: Path) -> None:
        """A truncated JSON line among valid lines does not block an approved atlas task."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        valid_line = _verdict_lines()[0]
        truncated_line = '{"id": "some-task"'  # truncated, not valid JSON
        lines = [valid_line, truncated_line, "", ""]
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        _write_verdicts(verdict_path, lines)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}

    def test_blanks_after_valid_line_preserve_approval(self, tmp_path: Path) -> None:
        """Blank lines after a valid verdict line do not affect the result."""
        status_path = tmp_path / "status.json"
        _write_status(status_path, _make_rows())
        lines = [_verdict_lines()[0], "", "", ""]
        verdict_path = status_path.with_name("frontier-reviews.jsonl")
        _write_verdicts(verdict_path, lines)
        result = integrator._review_snapshot(status_path)
        ids = {t.id for t in result}
        assert ids == {"plain-7", "atlas-check"}
