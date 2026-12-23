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
