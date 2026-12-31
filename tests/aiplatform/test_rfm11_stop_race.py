"""Tests for run_triage stop-race and wont-fix decision scenarios."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.jobs.weekly_triage import run_triage
from aiplatform.maintenance.findings import Finding, Findings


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


def test_wont_fix_decision_with_reason() -> None:
    """Owner wont-fix decision keeps decision and reason, no status change."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "open",
        category="bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
    )

    def ask(messages: list[dict[str, str]]) -> str:
        # Return a verdict that is not real with wont-fix recommendation
        return json.dumps(
            {
                "real": False,
                "failing_test": "",
                "recommendation": "wont-fix",
            }
        )

    def write_request(key: str, value: str) -> str:
        raise AssertionError("write_request must not be called for wont-fix")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=write_request,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert report.real == 0
    assert report.doubted == 1
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    # Status should be unconfirmed (not real on open -> unconfirmed)
    current = findings.get("AAA")
    assert current.status == "unconfirmed"


@pytest.mark.parametrize("real", [True, False])
def test_owner_decision_during_the_call_wins(real: bool) -> None:
    """The Owner's answer while the model is asked is kept, whatever the model says."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open", evidence=("src/app/main.py:12::test_crash",))

    def ask(messages: list[dict[str, str]]) -> str:
        findings.set_status("AAA", "wont-fix", reason="Accepted for now")
        node = "src/app/main.py:12::test_crash" if real else ""
        return _make_reply(real=real, failing_test=node, recommendation="fix")

    def write_request(key: str, value: str) -> str:
        raise AssertionError("no request after the Owner decided")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=write_request,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert (report.real, report.doubted, report.unread, report.unsent) == (0, 0, 0, 0)
    assert report.requested == ()
    assert report.triaged == {"AAA": "2026-01-01"}
    current = findings.get("AAA")
    assert (current.status, current.reason) == ("wont-fix", "Accepted for now")


def test_real_verdict_with_proven_node() -> None:
    """Real verdict naming a proven node triggers write_request."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
    )

    captured: list[tuple[str, str]] = []

    def ask(messages: list[dict[str, str]]) -> str:
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:12::test_crash",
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

    assert report.checked == 1
    assert report.real == 1
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    assert len(captured) == 1
    # Finding should move from unconfirmed to open
    current = findings.get("AAA")
    assert current.status == "open"


def test_value_error_response_counts_unread() -> None:
    """ValueError from ask leaves status unchanged and counts unread."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open")

    def ask(messages: list[dict[str, str]]) -> str:
        raise ValueError("model error")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert report.real == 0
    assert report.doubted == 0
    assert report.unread == 1
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    current = findings.get("AAA")
    assert current.status == "open"


def test_invalid_json_counts_unread() -> None:
    """Invalid JSON from ask leaves status unchanged and counts unread."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open")

    def ask(messages: list[dict[str, str]]) -> str:
        return "this is not json"

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert report.real == 0
    assert report.doubted == 0
    assert report.unread == 1
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    current = findings.get("AAA")
    assert current.status == "open"


def test_connection_error_propagates_on_second_call() -> None:
    """ConnectionError on second of two calls propagates; first stays unconfirmed."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open", location="src/app/main.py:12")
    _make_finding(findings, "BBB", "open", location="src/app/main.py:13")

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _make_reply(real=False, failing_test="", recommendation="not a bug")
        raise ConnectionError("network failure")

    try:
        run_triage(
            findings=findings,
            repo="demo",
            ask=ask,
            write_request=lambda k, v: "written",
            stop=lambda: False,
            triaged={},
            today="2026-01-01",
        )
        raise AssertionError("ConnectionError should have propagated")
    except ConnectionError:
        pass

    # First finding should have been changed to unconfirmed
    aaa = findings.get("AAA")
    assert aaa.status == "unconfirmed"
    # Second finding should still be open (error propagated before processing)
    bbb = findings.get("BBB")
    assert bbb.status == "open"


def test_stop_called_before_each_iteration() -> None:
    """Stop is called before each ask iteration."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open", location="src/app/main.py:12")
    _make_finding(findings, "BBB", "open", location="src/app/main.py:13")
    _make_finding(findings, "CCC", "open", location="src/app/main.py:14")

    stop_calls: list[int] = []
    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        return _make_reply(real=True, failing_test="src/app/main.py:12::test_aaa")

    def stop() -> bool:
        stop_calls.append(call_count)
        return call_count >= 1

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=stop,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert report.real == 1
    assert report.triaged == {"AAA": "2026-01-01"}
    # stop was called before ask (call_count=0) and before second ask (call_count=1)
    assert stop_calls == [0, 1]


def test_stop_after_one_has_checked_one_and_dates_only_for_answered() -> None:
    """Stop after one means checked=1 and triaged only for the answered item."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open", location="src/app/main.py:12")
    _make_finding(findings, "BBB", "open", location="src/app/main.py:13")
    _make_finding(findings, "CCC", "open", location="src/app/main.py:14")

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        return _make_reply(real=True, failing_test="src/app/main.py:12::test_aaa")

    def stop() -> bool:
        return call_count >= 1

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=stop,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 1
    assert report.real == 1
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}


def test_multiple_findings_with_mixed_outcomes() -> None:
    """Multiple findings with real, not-real, and ValueError outcomes."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_aaa",),
    )
    _make_finding(findings, "BBB", "open", location="src/app/main.py:13")
    _make_finding(findings, "CCC", "open", location="src/app/main.py:14")

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _make_reply(
                real=True,
                failing_test="src/app/main.py:12::test_aaa",
                recommendation="fix",
            )
        if call_count == 2:
            raise ValueError("model error")
        return _make_reply(real=False, failing_test="", recommendation="not a bug")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 3
    assert report.real == 1
    assert report.doubted == 1
    assert report.unread == 1
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01", "BBB": "2026-01-01", "CCC": "2026-01-01"}
    # AAA should be open (real verdict on unconfirmed)
    aaa = findings.get("AAA")
    assert aaa.status == "open"
    # BBB should still be open (ValueError leaves status unchanged)
    bbb = findings.get("BBB")
    assert bbb.status == "open"
    # CCC should be unconfirmed (not-real verdict on open)
    ccc = findings.get("CCC")
    assert ccc.status == "unconfirmed"


def test_date_updated_for_answered_items() -> None:
    """Dates are updated only for items that were answered (not skipped by stop)."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open", location="src/app/main.py:12")
    _make_finding(findings, "BBB", "open", location="src/app/main.py:13")

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        return _make_reply(real=True, failing_test="src/app/main.py:12::test_aaa")

    def stop() -> bool:
        return call_count >= 1

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=stop,
        triaged={},
        today="2026-01-01",
    )

    # Only AAA should be in triaged (BBB was skipped by stop)
    assert report.triaged == {"AAA": "2026-01-01"}
    assert "BBB" not in report.triaged
