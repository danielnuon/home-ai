"""Tests for the report text generation in local_review."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr

TASKS = [
    {"id": "b", "local_review": {"verdict": "approve", "blocks": False}},
    {"id": "a", "local_review": {"verdict": "changes", "blocks": True}},
]
FRONTIER = {
    "b": {"id": "b", "verdict": "as_is"},
    "a": {"id": "a", "verdict": "fix", "confirmed": True, "defect": "x|y"},
}
EXPECTED = """# Local reviewer compared with the frontier reviews

- Defects it caught: 1 of 1 (100%)
- False alarms on good branches: 0 of 1 (0%)
- Waiting for someone to compare the findings: 0

## Totals

- agree: 1
- catch: 1

## By task

| Task | Frontier | Local | Result | Defect |
|---|---|---|---|---|
| a | fix | changes | catch | x/y |
| b | as_is | approve | agree |  |
"""


def test_report_with_data():
    """Verify report output matches the expected Markdown for TASKS and FRONTIER."""
    assert lr.report(TASKS, FRONTIER, []) == EXPECTED


def test_report_empty():
    """Verify report handles empty inputs with 'no data yet' messages."""
    result = lr.report([], {}, [])
    assert "no data yet" in result
    assert "no data yet" in result
    assert "- nothing reviewed yet" in result
    assert "Nothing yet." in result
    assert "could not be read" not in result


def test_report_with_problems():
    """Verify report appends problems section when problems list is non-empty."""
    result = lr.report(TASKS, FRONTIER, ["line 3: not JSON"])
    assert result == EXPECTED + "\n## Lines that could not be read\n\n- line 3: not JSON\n"


def test_report_missing_local_review_key():
    """Tasks without local_review key and with local_review=None don't raise."""
    result = lr.report([*TASKS, {"id": "c"}, {"id": "d", "local_review": None}], FRONTIER, [])
    assert result == EXPECTED


def test_report_no_local_in_totals():
    """A frontier id with no local review shows in no_local count."""
    extra_frontier = {**FRONTIER, "c": {"id": "c", "verdict": "fix"}}
    extra_tasks = [*TASKS, {"id": "c"}]
    result = lr.report(extra_tasks, extra_frontier, [])
    assert "- no_local: 1" in result
    for line in result.split("\n"):
        assert not line.startswith("| c |")


def test_report_problems_joined():
    """Multiple problems are joined with one line break, not separated by blank lines."""
    result = lr.report(TASKS, FRONTIER, ["line 3: not JSON", "line 5: bad id"])
    assert result.endswith(
        "\n## Lines that could not be read\n\n- line 3: not JSON\n- line 5: bad id\n"
    )


def test_report_empty_count():
    """Verify report handles empty inputs with 'no data yet' messages."""
    result = lr.report([], {}, [])
    assert result.count("no data yet") == 2


def test_share():
    """Verify _share produces the correct share strings."""
    assert lr._share((1, 3)) == "1 of 3 (33%)"
    assert lr._share((2, 3)) == "2 of 3 (67%)"
