"""Tests: burst=allowed only when job=code and data_class=public."""

import pytest

from tests.aiplatform.test_queue_burst_marker import tq

CASES = [
    ("draft", "public", "allowed", None),
    ("triage", "public", "allowed", None),
    ("summarize", "public", "allowed", None),
    ("unknown", "public", "allowed", None),
    ("code", "internal", "allowed", None),
    ("code", "restricted", "allowed", None),
    ("code", "unknown", "allowed", None),
    ("code", "public", "allowed", "allowed"),
]


@pytest.mark.parametrize("job,data_class,burst_meta,expected", CASES)
def test_burst_marker(job: str, data_class: str, burst_meta: str, expected: str | None):
    """burst=allowed only when job=code and data_class=public."""
    meta: dict[str, str] = {"id": "x", "burst": burst_meta, "job": job, "data_class": data_class}
    task = tq.new_task("x", meta, None)
    assert task.get("burst") == expected
