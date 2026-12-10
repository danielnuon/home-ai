"""Tests for Findings.export_jsonl."""

import json
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.maintenance.findings import Findings, parse_record

GOOD = {
    "rule": "ruff:F401",
    "category": "dead-code",
    "title": "Unused import",
    "location": "src/app/main.py:12",
    "severity": 2,
    "confidence": 5,
    "blast_radius": 1,
    "effort": 1,
}


@pytest.fixture
def register() -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def rec(repo: str = "demo", **changes: object):
    """A parsed record: GOOD with changes."""
    return parse_record(json.dumps(GOOD | changes), repo)


EXPECTED_KEYS = frozenset(
    [
        "id",
        "category",
        "title",
        "location",
        "severity",
        "confidence",
        "blast_radius",
        "effort",
        "priority",
        "evidence",
        "status",
        "link",
        "first_seen",
        "last_seen",
    ]
)


def test_empty_register_exports_empty_string(register: Findings) -> None:
    """Empty register exports an empty string."""
    assert register.export_jsonl("demo") == ""


def test_one_finding_exports_one_line(register: Findings) -> None:
    """One finding exports one line ending in newline with 14 keys."""
    r = rec()
    register.record(r)
    result = register.export_jsonl("demo")
    assert result.endswith("\n")
    line = result.rstrip("\n")
    obj = json.loads(line)
    assert set(obj.keys()) == EXPECTED_KEYS
    assert obj["priority"] == 10.0
    assert isinstance(obj["evidence"], list)


def test_two_findings_ordered_by_id(register: Findings) -> None:
    """Two findings: lines ordered by id."""
    r1 = rec()
    r2 = rec(rule="ruff:F402", title="Unused import 2")
    register.record(r1)
    register.record(r2)
    result = register.export_jsonl("demo")
    lines = result.strip("\n").split("\n")
    assert len(lines) == 2
    obj1 = json.loads(lines[0])
    obj2 = json.loads(lines[1])
    assert obj1["id"] < obj2["id"]


def test_another_repo_not_exported(register: Findings) -> None:
    """Another repo's finding is not exported."""
    r = rec(repo="other")
    register.record(r)
    assert register.export_jsonl("demo") == ""


def test_quote_and_non_ascii_round_trip(register: Findings) -> None:
    """A title with a quote and a non-ASCII character round-trips through json.loads."""
    r = rec(title='Say "hello" — café')
    register.record(r)
    result = register.export_jsonl("demo")
    obj = json.loads(result.strip("\n"))
    assert obj["title"] == 'Say "hello" — café'


def test_priority_1_3_exports_as_0_33(register: Findings) -> None:
    """Priority 1/3 (scores 1,1,1,3) exports as 0.33."""
    r = rec(severity=1, confidence=1, blast_radius=1, effort=3)
    register.record(r)
    result = register.export_jsonl("demo")
    obj = json.loads(result.strip("\n"))
    assert obj["priority"] == 0.33


def test_detail_with_newline_no_embedded_newline(register: Findings) -> None:
    """Each line has no embedded newline even when detail contains one."""
    r = rec(detail="line1\nline2")
    register.record(r)
    result = register.export_jsonl("demo")
    lines = result.split("\n")
    # result ends with \n, so split gives [..., ""]
    assert len(lines) == 2
    assert lines[1] == ""
    obj = json.loads(lines[0])
    assert obj["title"] == "Unused import"
