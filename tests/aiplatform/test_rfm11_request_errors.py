"""Tests for run_triage with real in-memory findings and synthetic model replies."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

from aiplatform.jobs.weekly_triage import run_triage
from aiplatform.maintenance.findings import Finding, Findings


def _make_findings() -> Findings:
    """Create an in-memory Findings register with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def _make_finding(
    findings: Findings,
    id: str,
    status: str,
    category: str = "bug",
    title: str = "Test bug",
    location: str = "src/app/main.py:12",
    evidence: tuple[str, ...] = ("src/app/main.py:12::test_something",),
    severity: int = 3,
    confidence: int = 4,
    blast_radius: int = 2,
    effort: int = 1,
) -> Finding:
    """Insert a finding into the in-memory register and return it."""
    fp = hashlib.sha256(f"demo\0{category}\0{location}".encode()).hexdigest()
    findings.conn.execute(
        "INSERT INTO findings "
        "(id, repo, fingerprint, title, detail, location, category, "
        "severity, confidence, blast_radius, effort, evidence_json, "
        "status, link, reason, first_seen, last_seen, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)",
        (
            id,
            "demo",
            fp,
            title,
            "detail",
            location,
            category,
            severity,
            confidence,
            blast_radius,
            effort,
            json.dumps(list(evidence)),
            status,
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
        ),
    )
    return findings.get(id)


def _make_reply(
    real: bool = True,
    failing_test: str = "",
    recommendation: str = "fix",
) -> str:
    """Build a valid JSON verdict reply string."""
    return json.dumps(
        {
            "real": real,
            "failing_test": failing_test,
            "recommendation": recommendation,
        }
    )


def test_three_open_bugs_first_unconfirmed_genuine_failing_test() -> None:
    """Three open bug findings with distinct evidence; first unconfirmed gets genuine failing test."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        title="First bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
        severity=5,
        confidence=5,
        blast_radius=3,
        effort=1,
    )
    _make_finding(
        findings,
        "BBB",
        "open",
        category="bug",
        title="Second bug",
        location="src/app/main.py:13",
        evidence=("src/app/main.py:13::test_crash",),
        severity=4,
        confidence=4,
        blast_radius=2,
        effort=1,
    )
    _make_finding(
        findings,
        "CCC",
        "open",
        category="bug",
        title="Third bug",
        location="src/app/main.py:14",
        evidence=("src/app/main.py:14::test_crash",),
        severity=3,
        confidence=3,
        blast_radius=1,
        effort=1,
    )

    captured: list[tuple[str, str]] = []
    ask_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal ask_count
        ask_count += 1
        if ask_count == 1:
            return _make_reply(
                real=True,
                failing_test="src/app/main.py:12::test_crash",
                recommendation="fix",
            )
        if ask_count == 2:
            return _make_reply(
                real=True,
                failing_test="src/app/main.py:13::test_crash",
                recommendation="fix",
            )
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:14::test_absent",
            recommendation="fix",
        )

    def write_request(key: str, value: str) -> str:
        captured.append((key, value))
        return value

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=write_request,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 3
    assert report.real == 3
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01", "BBB": "2026-01-01", "CCC": "2026-01-01"}

    # AAA is now open (was unconfirmed, real verdict)
    aaa = findings.get("AAA")
    assert aaa.status == "open"

    # Verify the SHA256-based request key for AAA
    expected_key = "finding-" + hashlib.sha256(b"AAA").hexdigest()[:16]
    assert len(captured) == 2

    # First write should be for AAA with correct key and requirement(open_finding, node)
    first_key, first_value = captured[0]
    assert first_key == expected_key
    # requirement returns markdown with problem JSON and requirement section
    problem_json = json.dumps(
        {"id": "AAA", "title": "First bug", "location": "src/app/main.py:12"},
        separators=(",", ":"),
    )
    assert problem_json in first_value
    assert "src/app/main.py:12::test_crash" in first_value

    # Second write should be for BBB
    bbb_key = "finding-" + hashlib.sha256(b"BBB").hexdigest()[:16]
    second_key, _second_value = captured[1]
    assert second_key == bbb_key

    # Verify BBB is still open
    bbb = findings.get("BBB")
    assert bbb.status == "open"


def test_write_request_raises_oserror_first_succeeds_second() -> None:
    """First write_request raises OSError; second succeeds with a fixed path."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        title="First bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
        severity=5,
        confidence=5,
        blast_radius=3,
        effort=1,
    )
    _make_finding(
        findings,
        "BBB",
        "open",
        category="bug",
        title="Second bug",
        location="src/app/main.py:13",
        evidence=("src/app/main.py:13::test_crash",),
        severity=4,
        confidence=4,
        blast_radius=2,
        effort=1,
    )

    captured: list[tuple[str, str]] = []
    ask_count = 0
    write_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal ask_count
        ask_count += 1
        if ask_count == 1:
            return _make_reply(
                real=True,
                failing_test="src/app/main.py:12::test_crash",
                recommendation="fix",
            )
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:13::test_crash",
            recommendation="fix",
        )

    def write_request(key: str, value: str) -> str:
        nonlocal write_count
        write_count += 1
        if write_count == 1:
            raise OSError("disk full")
        captured.append((key, value))
        return value

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=write_request,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 2
    assert report.real == 2
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 1
    assert len(captured) == 1


def test_third_answer_names_plausible_test_absent_from_evidence() -> None:
    """Third answer names a plausible test at the same path absent from scanner evidence."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        title="First bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
        severity=5,
        confidence=5,
        blast_radius=3,
        effort=1,
    )

    captured: list[tuple[str, str]] = []

    def ask(messages: list[dict[str, str]]) -> str:
        # Returns a plausible test at the same location but not in evidence
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:12::test_plausible",
            recommendation="fix",
        )

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=captured.append,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    # proven_test returns empty because failing_test not in evidence
    # So outcome is "real" with empty result - no write_request called
    assert report.checked == 1
    assert report.real == 1
    assert report.unsent == 0
    assert len(captured) == 0
    # Status should be open (was unconfirmed, real verdict with proven_test returning "")
    aaa = findings.get("AAA")
    assert aaa.status == "open"


def test_disallowed_backtick_in_proven_node_gives_unsent_zero_calls() -> None:
    """Disallowed backtick in an otherwise proven node gives unsent and zero calls."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        title="First bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_backtick`",),
        severity=5,
        confidence=5,
        blast_radius=3,
        effort=1,
    )

    captured: list[tuple[str, str]] = []

    def ask(messages: list[dict[str, str]]) -> str:
        # Returns a verdict with a backtick in failing_test that matches evidence
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:12::test_backtick`",
            recommendation="fix",
        )

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=captured.append,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    # proven_test returns the test string since it's in evidence and starts with location
    # but requirement raises ValueError for backtick, so outcome is "unsent"
    assert report.checked == 1
    assert report.real == 1
    assert report.unsent == 1
    assert len(captured) == 0
    # Status should be open (was unconfirmed, real verdict)
    aaa = findings.get("AAA")
    assert aaa.status == "open"
