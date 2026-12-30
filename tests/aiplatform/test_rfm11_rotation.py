"""Tests for rotate-20-first-newer then older in run_triage."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

from aiplatform.jobs.weekly_triage import run_triage
from aiplatform.maintenance.findings import Findings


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
    first_seen: str = "2026-01-01T00:00:00+00:00",
    repo: str = "demo",
) -> None:
    """Insert a finding into the in-memory register."""
    fp = hashlib.sha256(f"{repo}\0{category}\0{location}".encode()).hexdigest()
    findings.conn.execute(
        "INSERT INTO findings "
        "(id, repo, fingerprint, title, detail, location, category, "
        "severity, confidence, blast_radius, effort, evidence_json, "
        "status, link, reason, first_seen, last_seen, updated) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)",
        (
            id,
            repo,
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
            first_seen,
            first_seen,
            first_seen,
        ),
    )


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


def _make_findings_25_eligible() -> Findings:
    """Create 25 eligible findings plus a fixed one and another repo."""
    findings = _make_findings()

    # 20 higher-priority findings (priority=125.0) with distinct first_seen dates
    for i in range(20):
        loc = f"src/app/module{i}.py:1"
        _make_finding(
            findings,
            f"A{i:02d}",
            "open",
            category="bug",
            title=f"High priority bug {i}",
            location=loc,
            evidence=(f"{loc}::test_high_{i}",),
            severity=5,
            confidence=5,
            blast_radius=5,
            effort=1,
            first_seen=f"2026-01-{i + 1:02d}T00:00:00+00:00",
        )

    # 5 low-priority findings (priority=0.2)
    for i in range(5):
        loc = f"src/app/low{i}.py:1"
        _make_finding(
            findings,
            f"B{i:02d}",
            "open",
            category="bug",
            title=f"Low priority bug {i}",
            location=loc,
            evidence=(f"{loc}::test_low_{i}",),
            severity=1,
            confidence=1,
            blast_radius=1,
            effort=5,
            first_seen="2026-01-06T00:00:00+00:00",
        )

    # 1 fixed finding (should not be selected)
    _make_finding(
        findings,
        "FIXED",
        "fixed",
        category="bug",
        title="Fixed finding",
        location="src/app/fixed.py:1",
        evidence=("src/app/fixed.py:1::test_fixed",),
    )

    # 1 other repo finding (should not be selected)
    _make_finding(
        findings,
        "OTHER",
        "open",
        category="bug",
        title="Other repo finding",
        location="src/app/other.py:1",
        evidence=("src/app/other.py:1::test_other",),
        repo="other-repo",
    )

    return findings


def test_first_run_selects_20_higher_priority_findings() -> None:
    """First run selects exactly the 20 higher-priority findings."""
    findings = _make_findings_25_eligible()

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        user_content = messages[1]["content"]
        data = json.loads(user_content)
        return _make_reply(
            real=True,
            failing_test=f"{data['location']}::{data['title'].replace(' ', '_')}",
            recommendation="fix",
        )

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-10",
    )

    # 20 findings checked
    assert report.checked == 20
    # All real
    assert report.real == 20
    # None doubted, unread, unsent
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0

    # The selected IDs should be the 20 higher-priority ones (A00-A19)
    assert len(report.triaged) == 20

    # Verify fixed and other-repo are NOT in triaged
    assert "FIXED" not in report.triaged
    assert "OTHER" not in report.triaged

    # The first 20 should be the higher-priority ones (A00-A19)
    # sorted by triaged date (all empty => first_seen asc then id asc)
    expected_ids = tuple(f"A{i:02d}" for i in range(20))
    assert tuple(report.triaged.keys()) == expected_ids


def test_second_run_with_prior_dates_selects_5_other() -> None:
    """Second run passes first report dates and requires 5 other findings lead."""
    findings = _make_findings_25_eligible()

    # First run
    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        user_content = messages[1]["content"]
        data = json.loads(user_content)
        return _make_reply(
            real=True,
            failing_test=f"{data['location']}::{data['title'].replace(' ', '_')}",
            recommendation="fix",
        )

    report1 = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-10",
    )

    # Build triaged mapping from first run
    triaged = dict(report1.triaged)

    # Second run: the 20 already-triaged items have dates so they sort after
    # the 5 low-priority ones which have no triaged date (empty string sorts first)
    call_count = 0

    def ask2(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        user_content = messages[1]["content"]
        data = json.loads(user_content)
        return _make_reply(
            real=True,
            failing_test=f"{data['location']}::{data['title'].replace(' ', '_')}",
            recommendation="fix",
        )

    report2 = run_triage(
        findings=findings,
        repo="demo",
        ask=ask2,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged=triaged,
        today="2026-01-11",
    )

    # 5 other findings (B00-B04) should be selected first, then 15 from A
    assert report2.checked == 20
    assert report2.real == 20
    assert report2.doubted == 0
    assert report2.unread == 0
    assert report2.unsent == 0

    # The first 5 should be the low-priority B findings
    first_five = list(report2.triaged.keys())[:5]
    for i in range(5):
        assert first_five[i] == f"B{i:02d}"

    # Verify full triaged dates now include all 25 eligible
    all_triaged = set(triaged.keys()) | set(report2.triaged.keys())
    assert len(all_triaged) == 25
    for i in range(20):
        assert f"A{i:02d}" in all_triaged
    for i in range(5):
        assert f"B{i:02d}" in all_triaged


def test_stale_id_gets_pushed_back_in_rotation() -> None:
    """A stale id that was already triaged sorts after untriaged ones."""
    findings = _make_findings_25_eligible()

    # Pre-triage A00 (a stale/already-triaged id)
    pre_triaged = {"A00": "2025-12-01"}

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        user_content = messages[1]["content"]
        data = json.loads(user_content)
        return _make_reply(
            real=True,
            failing_test=f"{data['location']}::{data['title'].replace(' ', '_')}",
            recommendation="fix",
        )

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged=pre_triaged,
        today="2026-01-10",
    )

    # A00 has a pre-triaged date so it sorts after empty ones.
    # A01-A19 (19 items with empty dates) + B00 (1st empty) = 20 selected.
    # A00 gets pushed to position 20 and is NOT selected.
    assert report.checked == 20
    assert "A00" not in report.triaged
    # But B00 is selected instead (pushed in by rotation)
    assert "B00" in report.triaged


def test_fixed_and_other_repo_never_selected() -> None:
    """Fixed and other repo findings are never selected or retained."""
    findings = _make_findings_25_eligible()

    def ask(messages: list[dict[str, str]]) -> str:
        return _make_reply(real=True, failing_test="x::y", recommendation="fix")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-10",
    )

    assert "FIXED" not in report.triaged
    assert "OTHER" not in report.triaged


def test_stop_yields_no_calls_when_already_true() -> None:
    """Stop yields no calls when already true."""
    findings = _make_findings_25_eligible()

    def ask(messages: list[dict[str, str]]) -> str:
        raise AssertionError("ask should not be called")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: True,
        triaged={},
        today="2026-01-10",
    )

    assert report.checked == 0
    assert report.real == 0
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0
    assert report.requested == ()
    assert report.triaged == {}
