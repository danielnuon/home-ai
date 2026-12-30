"""Test raw line length guard in scan_parse."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import ruff_records

_SHORT = "a.py:1:1: E501 bad"
_BOUNDARY = _SHORT.ljust(8192, "x")


def test_long_line_at_limit_and_over_limit() -> None:
    """A line at the limit produces one record; one over produces none."""
    records = ruff_records(_BOUNDARY, "test-repo")
    assert len(records) == 1 and records[0].location == "a.py"

    records = ruff_records(_BOUNDARY + "x", "test-repo")
    assert len(records) == 0
