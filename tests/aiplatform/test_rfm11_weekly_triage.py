"""Tests for apply_verdict in weekly_triage."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

from aiplatform.jobs.finding_request import requirement
from aiplatform.jobs.triage_reply import Verdict
from aiplatform.jobs.weekly_triage import apply_verdict
from aiplatform.maintenance.findings import Finding, Findings

UTC = UTC


def _make_findings() -> Findings:
    """Create an in-memory Findings register."""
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
            3,
            4,
            2,
            1,
            json.dumps(list(evidence)),
            status,
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
        ),
    )
    return findings.get(id)


def test_open_not_real_becomes_unconfirmed() -> None:
    """Open finding with not-real verdict moves to unconfirmed."""
    findings = _make_findings()
    before = _make_finding(findings, "AAA", "open")
    verdict = Verdict(real=False, failing_test="", recommendation="doubt")

    outcome, result = apply_verdict(findings, before, verdict, lambda k, v: "written")

    assert outcome == "doubted"
    assert result == ""
    current = findings.get("AAA")
    assert current.status == "unconfirmed"


def test_unconfirmed_real_becomes_open() -> None:
    """Unconfirmed finding with real verdict moves to open."""
    findings = _make_findings()
    before = _make_finding(findings, "BBB", "unconfirmed")
    verdict = Verdict(
        real=True,
        failing_test="src/app/main.py:12::test_something",
        recommendation="fix",
    )

    outcome, result = apply_verdict(findings, before, verdict, lambda k, v: "written")

    assert outcome == "real"
    assert result == "written"
    current = findings.get("BBB")
    assert current.status == "open"


def test_status_changed_returns_changed() -> None:
    """If status changed during model call, returns changed."""
    findings = _make_findings()
    before = _make_finding(findings, "CCC", "open")
    # Simulate a status change between reading and calling apply_verdict
    findings.set_status("CCC", "unconfirmed")
    verdict = Verdict(real=False, failing_test="", recommendation="doubt")

    outcome, result = apply_verdict(findings, before, verdict, lambda k, v: "written")

    assert outcome == "changed"
    assert result == ""


def test_key_format_is_correct() -> None:
    """The key is 'finding-' plus first 16 hex chars of sha256 of id."""
    findings = _make_findings()
    # Evidence must match failing_test for proven_test to return a node
    before = _make_finding(
        findings,
        "DDD",
        "unconfirmed",
        evidence=("src/app/main.py:12::test_ddd",),
    )
    verdict = Verdict(
        real=True,
        failing_test="src/app/main.py:12::test_ddd",
        recommendation="fix",
    )

    captured_key: list[str] = []

    def capture_key(key: str, value: str) -> str:
        captured_key.append(key)
        return "written"

    outcome, _result = apply_verdict(findings, before, verdict, capture_key)

    expected_key = "finding-" + hashlib.sha256(b"DDD").hexdigest()[:16]
    assert captured_key[0] == expected_key
    assert outcome == "real"


def test_real_no_node_returns_real() -> None:
    """Real verdict with no proven node returns real with empty result."""
    findings = _make_findings()
    before = _make_finding(findings, "EEE", "open")
    verdict = Verdict(real=True, failing_test="", recommendation="fix")

    outcome, result = apply_verdict(findings, before, verdict, lambda k, v: "written")

    assert outcome == "real"
    assert result == ""


def test_requirement_value_error_returns_unsent() -> None:
    """If requirement rejects the node with ValueError, returns unsent."""
    findings = _make_findings()
    # Use a backtick in failing_test so proven_test passes but requirement fails
    before = _make_finding(
        findings,
        "FFF",
        "open",
        evidence=("src/app/main.py:12::test_f`",),
    )
    verdict = Verdict(
        real=True,
        failing_test="src/app/main.py:12::test_f`",
        recommendation="fix",
    )

    outcome, result = apply_verdict(findings, before, verdict, lambda k, v: "written")

    assert outcome == "unsent"
    assert result == ""


def test_write_request_exception_returns_unsent() -> None:
    """Exception from write_request returns unsent."""
    findings = _make_findings()
    before = _make_finding(
        findings,
        "GGG",
        "unconfirmed",
        evidence=("src/app/main.py:12::test_ggg",),
    )
    verdict = Verdict(
        real=True,
        failing_test="src/app/main.py:12::test_ggg",
        recommendation="fix",
    )

    def raise_error(key: str, value: str) -> str:
        raise RuntimeError("fail")

    outcome, result = apply_verdict(findings, before, verdict, raise_error)

    assert outcome == "unsent"
    assert result == ""


def test_unconfirmed_bug_genuine_evidence_full_flow() -> None:
    """Full flow: unconfirmed bug with genuine evidence, writer succeeds."""
    findings = _make_findings()
    before = _make_finding(
        findings,
        "HHH",
        "unconfirmed",
        category="bug",
        title="Bug in main",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_main_crash",),
    )
    verdict = Verdict(
        real=True,
        failing_test="src/app/main.py:12::test_main_crash",
        recommendation="fix",
    )

    captured: list[tuple[str, str]] = []

    def store(key: str, value: str) -> str:
        captured.append((key, value))
        return value

    outcome, result = apply_verdict(findings, before, verdict, store)

    assert outcome == "real"
    assert result == captured[0][1]
    assert len(captured) == 1
    expected_key = "finding-" + hashlib.sha256(b"HHH").hexdigest()[:16]
    assert captured[0][0] == expected_key

    # Verify the request text is correct
    current = findings.get("HHH")
    expected_req = requirement(current, "src/app/main.py:12::test_main_crash")
    assert captured[0][1] == expected_req
