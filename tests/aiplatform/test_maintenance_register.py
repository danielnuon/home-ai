"""Tests for Findings.register."""

import json
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.maintenance.findings import FindingError, Findings, parse_record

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


def test_empty_register_returns_empty_list(register: Findings) -> None:
    """Empty register returns []."""
    assert register.register("demo") == []


def test_three_findings_sorted_by_priority(register: Findings) -> None:
    """Three findings with priorities 10, 30, 0.2 come back 30, 10, 0.2."""
    r1 = rec(
        rule="ruff:F401", location="a.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )  # 10
    r2 = rec(
        rule="ruff:F402", location="b.py:1", severity=5, confidence=3, blast_radius=2, effort=1
    )  # 30
    r3 = rec(
        rule="ruff:F403", location="c.py:1", severity=1, confidence=1, blast_radius=1, effort=5
    )  # 0.2
    register.record(r1)
    register.record(r2)
    register.record(r3)
    findings = register.register("demo")
    assert [f.priority for f in findings] == [30.0, 10.0, 0.2]


def test_equal_priority_older_first_seen_first(register: Findings) -> None:
    """Equal priority: older first_seen first."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    f1 = Findings(conn, clock=lambda: datetime(2026, 12, 11, 12, 0, tzinfo=UTC))
    f2 = Findings(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
    r1 = rec(
        rule="ruff:F401", location="a.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    r2 = rec(
        rule="ruff:F402", location="b.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    f1.record(r1)
    f2.record(r2)
    findings = f1.register("demo")
    assert findings[0].first_seen < findings[1].first_seen


def test_equal_priority_and_first_seen_by_id(register: Findings) -> None:
    """Equal priority and first_seen: by id."""
    r1 = rec(
        rule="ruff:F401", location="a.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    r2 = rec(
        rule="ruff:F402", location="b.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    register.record(r1)
    register.record(r2)
    findings = register.register("demo")
    assert findings[0].id < findings[1].id


def test_statuses_filter_out_wont_fix(register: Findings) -> None:
    """statuses=("open",) leaves out a wont-fix finding."""
    r1 = rec(
        rule="ruff:F401", location="a.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    r2 = rec(
        rule="ruff:F402", location="b.py:1", severity=2, confidence=5, blast_radius=1, effort=1
    )
    register.record(r1)
    register.record(r2)
    conn = register.conn
    conn.execute("UPDATE findings SET status = 'wont-fix' WHERE status = 'open' LIMIT 1")
    findings = register.register("demo", statuses=("open",))
    assert len(findings) == 1
    assert findings[0].status == "open"


def test_another_repos_findings_left_out(register: Findings) -> None:
    """Another repo's findings are left out."""
    r1 = rec(
        repo="demo",
        rule="ruff:F401",
        location="a.py:1",
        severity=2,
        confidence=5,
        blast_radius=1,
        effort=1,
    )
    r2 = rec(
        repo="other",
        rule="ruff:F402",
        location="b.py:1",
        severity=2,
        confidence=5,
        blast_radius=1,
        effort=1,
    )
    register.record(r1)
    register.record(r2)
    findings = register.register("demo")
    assert len(findings) == 1
    assert findings[0].repo == "demo"


def test_invalid_statuses_raise_finding_error(register: Findings) -> None:
    """statuses=("closed",) raises FindingError; statuses=("open", "x' OR 1=1 --") raises it too."""
    with pytest.raises(FindingError):
        register.register("demo", statuses=("closed",))
    with pytest.raises(FindingError):
        register.register("demo", statuses=("open", "x' OR 1=1 --"))


def test_empty_statuses_returns_empty_list(register: Findings) -> None:
    """statuses=() returns []."""
    assert register.register("demo", statuses=()) == []
