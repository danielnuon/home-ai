"""Tests for run_triage in weekly_triage."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime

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


def test_empty_findings_returns_zero_report() -> None:
    """Empty findings returns a report with all zeros."""
    findings = _make_findings()

    def ask(messages: list[dict[str, str]]) -> str:
        raise AssertionError("ask should not be called")

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert report.checked == 0
    assert report.real == 0
    assert report.doubted == 0
    assert report.unread == 0
    assert report.unsent == 0
    assert report.requested == ()
    assert report.triaged == {}


def test_stop_after_one() -> None:
    """Stop callback stops triage after one finding."""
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
    assert report.unread == 0
    assert report.doubted == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}


def test_real_verdict_full_flow() -> None:
    """Real verdict with genuine evidence triggers a write request."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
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
    assert report.unread == 0
    assert report.doubted == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    assert len(captured) == 1
    # Verify the finding status changed to open
    current = findings.get("AAA")
    assert current.status == "open"


def test_verdict_not_real_becomes_doubted() -> None:
    """Not-real verdict on an open finding moves it to unconfirmed."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open")

    def ask(messages: list[dict[str, str]]) -> str:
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

    assert report.checked == 1
    assert report.real == 0
    assert report.doubted == 1
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    current = findings.get("AAA")
    assert current.status == "unconfirmed"


def test_ask_returns_value_error_counts_unread() -> None:
    """ValueError from ask counts as unread and does not change status."""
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


def test_parse_verdict_returns_value_error_counts_unread() -> None:
    """ValueError from parse_verdict counts as unread and does not change status."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open")

    def ask(messages: list[dict[str, str]]) -> str:
        return "not a json reply"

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


def test_write_request_exception_counts_unsent() -> None:
    """Exception from write_request returns unsent and keeps real count."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        evidence=("src/app/main.py:12::test_crash",),
    )

    def ask(messages: list[dict[str, str]]) -> str:
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:12::test_crash",
            recommendation="fix",
        )

    def write_request(key: str, value: str) -> str:
        raise RuntimeError("disk full")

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
    assert report.unsent == 1
    assert report.triaged == {"AAA": "2026-01-01"}


def test_status_changed_during_ask_counts_changed() -> None:
    """No status write after Owner closed one during ask."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "open",
        category="bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_crash",),
    )

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        # After the first ask call, change the finding status to simulate
        # an external change (e.g., Owner triaged it differently)
        if call_count == 1:
            findings.set_status("AAA", "unconfirmed")
        return _make_reply(
            real=True,
            failing_test="src/app/main.py:12::test_crash",
            recommendation="fix",
        )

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
    assert report.unread == 0
    assert report.unsent == 0
    assert report.triaged == {"AAA": "2026-01-01"}
    # The finding should still be unconfirmed (no status write happened)
    current = findings.get("AAA")
    assert current.status == "unconfirmed"


def test_multiple_findings_with_mixed_outcomes() -> None:
    """Multiple findings with real, doubtful, and unread outcomes."""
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
        elif call_count == 2:
            return _make_reply(real=False, failing_test="", recommendation="not a bug")
        else:
            raise ValueError("model error")

    captured: list[tuple[str, str]] = []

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
    assert report.real == 1
    assert report.doubted == 1
    assert report.unread == 1
    assert report.unsent == 0
    assert len(captured) == 1
    assert report.triaged == {
        "AAA": "2026-01-01",
        "BBB": "2026-01-01",
        "CCC": "2026-01-01",
    }


def test_no_mutate_input_triaged() -> None:
    """Input triaged mapping is not mutated."""
    findings = _make_findings()
    _make_finding(findings, "AAA", "open")

    original_triaged: dict[str, str] = {"BBB": "2025-12-01"}
    original_copy = dict(original_triaged)

    def ask(messages: list[dict[str, str]]) -> str:
        return _make_reply(real=True, failing_test="src/app/main.py:12::test_aaa")

    run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=lambda: False,
        triaged=original_triaged,
        today="2026-01-01",
    )

    assert original_triaged == original_copy


def test_requested_holds_nonempty_writes_in_order() -> None:
    """Requested holds nonempty paths returned by successful writes in order."""
    findings = _make_findings()
    _make_finding(
        findings,
        "AAA",
        "unconfirmed",
        category="bug",
        location="src/app/main.py:12",
        evidence=("src/app/main.py:12::test_aaa",),
    )
    _make_finding(
        findings,
        "BBB",
        "unconfirmed",
        category="bug",
        location="src/app/main.py:13",
        evidence=("src/app/main.py:13::test_bbb",),
    )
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
        elif call_count == 2:
            return _make_reply(
                real=True,
                failing_test="src/app/main.py:13::test_bbb",
                recommendation="fix",
            )
        else:
            return _make_reply(real=False, failing_test="", recommendation="not a bug")

    def write_request(key: str, value: str) -> str:
        return f"RR-{key}"

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=write_request,
        stop=lambda: False,
        triaged={},
        today="2026-01-01",
    )

    assert len(report.requested) == 2
    assert report.requested[0].startswith("RR-finding-")
    assert report.requested[1].startswith("RR-finding-")
    assert report.requested[0] != report.requested[1]


def test_prior_dates_kept_and_stop_after_two() -> None:
    """25 findings, 3 with prior dates, stop after 2 answers.

    The report's triaged keeps every date select_week kept, has today for
    the 2 answered, and the input mapping is unchanged.
    """
    findings = _make_findings()
    # Create 25 findings
    for i in range(25):
        _make_finding(
            findings,
            f"ID{i:03d}",
            "open",
            location=f"src/app/main.py:{12 + i}",
        )

    # 3 findings have earlier dates in triaged
    prior_dates_input = {
        "ID000": "2025-12-01",
        "ID001": "2025-12-02",
        "ID002": "2025-12-03",
    }
    original_copy = dict(prior_dates_input)

    call_count = 0

    def ask(messages: list[dict[str, str]]) -> str:
        nonlocal call_count
        call_count += 1
        return _make_reply(
            real=True,
            failing_test=f"src/app/main.py:{12 + call_count - 1}::test_foo",
            recommendation="fix",
        )

    def stop() -> bool:
        return call_count >= 2

    report = run_triage(
        findings=findings,
        repo="demo",
        ask=ask,
        write_request=lambda k, v: "written",
        stop=stop,
        triaged=prior_dates_input,
        today="2026-01-01",
    )

    # Input mapping is unchanged
    assert prior_dates_input == original_copy

    # 2 answers were made
    assert report.checked == 2
    assert report.real == 2

    # select_week sorts by triaged.get(key, "") so empty-string entries come
    # first (ID003, ID004), then date-sorted entries (ID000, ID001, ID002).
    # The first 2 selected are ID003 and ID004, both get today.
    # The 3 prior-date entries are kept in the report's triaged with their dates.
    assert report.triaged["ID003"] == "2026-01-01"
    assert report.triaged["ID004"] == "2026-01-01"
    assert report.triaged["ID000"] == "2025-12-01"
    assert report.triaged["ID001"] == "2025-12-02"
    assert report.triaged["ID002"] == "2025-12-03"
