"""Pipeline C's findings register: untrusted scanner records, status moves, eligibility (18)."""

import json
import sqlite3
from datetime import UTC, datetime

import pytest

from aiplatform.maintenance import findings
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
    """A ``Findings`` over an in-memory ``tasks.db`` with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))


def add(register: Findings, fid: str = "F-000001", status: str = "open") -> str:
    """Insert a finding directly (``record`` is the local agent's)."""
    register.conn.execute(
        "INSERT INTO findings (id, repo, fingerprint, title, category, severity, confidence, "
        "blast_radius, effort, status, first_seen, last_seen, updated) "
        "VALUES (?, 'demo', ?, 'T', 'bug', 3, 3, 3, 1, ?, 'c', 'c', 'c')",
        (fid, fid, status),
    )
    return fid


def test_a_good_record_parses_under_the_callers_repo() -> None:
    """A valid line parses; the repository is the caller's."""
    record = parse_record(json.dumps(GOOD), "demo")
    assert record.repo == "demo"
    assert record.evidence == ()
    assert parse_record(json.dumps(GOOD | {"detail": "a\n\tb"}), "demo").detail == "a\n\tb"
    assert record.fingerprint == parse_record(json.dumps(GOOD | {"title": "x"}), "demo").fingerprint
    assert record.fingerprint != parse_record(json.dumps(GOOD), "other").fingerprint


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[]",
        json.dumps(GOOD | {"repo": "other"}),
        json.dumps(GOOD | {"category": "rewrite"}),
        json.dumps(GOOD | {"category": []}),
        json.dumps(GOOD | {"category": {"a": 1}}),
        json.dumps(GOOD | {"severity": 6}),
        json.dumps(GOOD | {"severity": True}),
        json.dumps(GOOD | {"effort": 0}),
        json.dumps(GOOD | {"location": "../etc/passwd"}),
        json.dumps(GOOD | {"location": "/etc/passwd"}),
        json.dumps(GOOD | {"location": "src//a.py"}),
        json.dumps(GOOD | {"title": "a\x1b[31m"}),
        json.dumps(GOOD | {"title": "x" * 201}),
        json.dumps(GOOD | {"title": "  "}),
        json.dumps(GOOD | {"evidence": ["a"] * 11}),
        json.dumps(GOOD | {"evidence": [{"a": 1}]}),
        json.dumps({k: v for k, v in GOOD.items() if k != "rule"}),
        "[" * 10000,
        " " * 20001,
        json.dumps(GOOD | {"location": "src/a.py:12:evil"}),
        json.dumps(GOOD | {"title": "admin\u202etxt.exe"}),
        json.dumps(GOOD | {"title": "two\nlines"}),
        json.dumps(GOOD | {"detail": "bell\x07"}),
    ],
)
def test_hostile_records_are_refused(line: str) -> None:
    """Unknown keys, bad scores, unsafe paths, control characters and oversize text are refused."""
    with pytest.raises(FindingError):
        parse_record(line, "demo")


def test_status_moves_follow_the_register(register: Findings) -> None:
    """Moves outside MOVES are refused and leave the row unchanged."""
    fid = add(register)
    with pytest.raises(FindingError, match="cannot go from open to fixed"):
        register.set_status(fid, "fixed")
    register.set_status(fid, "fix-in-review", link="RR-ABCDEF")
    register.set_status(fid, "fixed")
    assert register.get(fid).link == "RR-ABCDEF"
    register.set_status(fid, "open")
    assert register.get(fid).link is None


def test_links_and_reasons_are_required(register: Findings) -> None:
    """Review needs an RR- link, a proposal a WI- link, won't-fix a reason."""
    fid = add(register)
    for status, link in (
        ("fix-in-review", None),
        ("fix-in-review", "WI-ABCDEF"),
        ("proposed", "RR-ABCDEF"),
    ):
        with pytest.raises(FindingError, match="link"):
            register.set_status(fid, status, link=link)
    with pytest.raises(FindingError, match="reason"):
        register.set_status(fid, "wont-fix", reason=" ")
    register.set_status(fid, "wont-fix", reason="vendored")
    assert register.get(fid).reason == "vendored"
    with pytest.raises(FindingError, match="unknown status"):
        register.set_status(fid, "closed")


def test_eligibility_follows_18_5_and_the_level() -> None:
    """Fix needs level fix and confidence 3; scan turns fixes into proposals; never stays never."""
    assert findings.action("bug", 3, "fix") == "fix"
    assert findings.action("bug", 2, "fix") == "report"
    assert findings.action("bug", 5, "scan") == "proposal"
    assert findings.action("bug", 5, "off") == "report"
    assert findings.action("dependency-major", 5, "fix") == "proposal"
    assert findings.action("feature", 5, "fix") == "never"
    assert findings.action("r3", 1, "off") == "never"
    with pytest.raises(FindingError):
        findings.action("bug", 3, "auto")


def test_scores_are_checked_by_the_database(register: Findings) -> None:
    """A score outside 1-5 or an unknown status cannot be stored even by direct SQL."""
    with pytest.raises(sqlite3.IntegrityError):
        add(register, status="closed")
    with pytest.raises(sqlite3.IntegrityError):
        register.conn.execute(
            "INSERT INTO findings (id, repo, fingerprint, title, category, severity, confidence, "
            "blast_radius, effort, status, first_seen, last_seen, updated) "
            "VALUES ('F-2', 'demo', 'x', 'T', 'bug', 0, 3, 3, 1, 'open', 'c', 'c', 'c')"
        )


def test_priority_formula() -> None:
    """Priority is severity x confidence x blast radius / effort."""
    assert findings.priority(5, 4, 3, 2) == 30
    assert findings.priority(1, 1, 1, 5) == pytest.approx(0.2)
