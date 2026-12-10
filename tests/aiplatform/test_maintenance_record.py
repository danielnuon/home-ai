"""Tests for Findings.record."""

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


def test_new_record_returns_id_and_true(register: Findings) -> None:
    """A new record returns (id, True) with id matching F-HEX6 and open status."""
    r = rec()
    fid, new = register.record(r)
    assert new is True
    assert fid.startswith("F-")
    assert len(fid) == 8
    f = register.get(fid)
    assert f.status == "open"
    assert f.evidence == ()
    assert f.severity == 2
    assert f.confidence == 5
    assert f.blast_radius == 1
    assert f.effort == 1
    assert f.first_seen == "2026-12-10T12:00:00+00:00"
    assert f.last_seen == "2026-12-10T12:00:00+00:00"
    assert f.updated == "2026-12-10T12:00:00+00:00"


def test_same_record_returns_same_id_and_false(register: Findings) -> None:
    """Recording the same record again returns (same id, False) with updated fields."""
    r = rec()
    fid, new = register.record(r)
    assert new is True
    r2 = rec(title="New title", severity=4)
    fid2, new2 = register.record(r2)
    assert new2 is False
    assert fid2 == fid
    f = register.get(fid)
    assert f.title == "New title"
    assert f.severity == 4
    assert f.first_seen == "2026-12-10T12:00:00+00:00"
    assert f.last_seen == "2026-12-10T12:00:00+00:00"


def test_same_record_later_clock_updates_last_seen(register: Findings) -> None:
    """A second Findings on the same conn with a later clock shows last_seen moved."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    f1 = Findings(conn, clock=lambda: datetime(2026, 12, 10, 12, 0, tzinfo=UTC))
    r = rec()
    fid, _ = f1.record(r)
    f2 = Findings(conn, clock=lambda: datetime(2026, 12, 11, 12, 0, tzinfo=UTC))
    r2 = rec(title="New title", severity=4)
    fid2, new2 = f2.record(r2)
    assert new2 is False
    assert fid2 == fid
    f = f2.get(fid)
    assert f.first_seen == "2026-12-10T12:00:00+00:00"
    assert f.last_seen == "2026-12-11T12:00:00+00:00"


def test_different_location_is_different_finding(register: Findings) -> None:
    """A different location is a different finding (two rows)."""
    r1 = rec(location="src/app/main.py:12")
    r2 = rec(location="src/app/main.py:20")
    fid1, new1 = register.record(r1)
    fid2, new2 = register.record(r2)
    assert new1 is True
    assert new2 is True
    assert fid1 != fid2
    assert register.get(fid1).location == "src/app/main.py:12"
    assert register.get(fid2).location == "src/app/main.py:20"


def test_same_rule_different_repo_is_different_finding(register: Findings) -> None:
    """The same rule in another repo is a different finding."""
    r1 = rec(repo="demo")
    r2 = rec(repo="other")
    fid1, new1 = register.record(r1)
    fid2, new2 = register.record(r2)
    assert new1 is True
    assert new2 is True
    assert fid1 != fid2


def test_evidence_round_trips_as_tuple(register: Findings) -> None:
    """Evidence ['log line', 'trace'] round-trips as a tuple."""
    r = rec(evidence=["log line", "trace"])
    fid, _ = register.record(r)
    f = register.get(fid)
    assert f.evidence == ("log line", "trace")


def test_wont_fix_status_kept(register: Findings) -> None:
    """Set wont-fix, record again: still wont-fix with reason vendored."""
    r = rec()
    fid, _ = register.record(r)
    register.set_status(fid, "wont-fix", reason="vendored")
    r2 = rec(title="New title")
    fid2, new2 = register.record(r2)
    assert new2 is False
    assert fid2 == fid
    f = register.get(fid)
    assert f.status == "wont-fix"
    assert f.reason == "vendored"


def test_regression_fixed_to_open(register: Findings) -> None:
    """Set fix-in-review then fixed, record again: status open, link None, reason seen again."""
    r = rec()
    fid, _ = register.record(r)
    register.set_status(fid, "fix-in-review", link="RR-ABCDEF")
    register.set_status(fid, "fixed")
    r2 = rec(title="New title")
    fid2, new2 = register.record(r2)
    assert new2 is False
    assert fid2 == fid
    f = register.get(fid)
    assert f.status == "open"
    assert f.link is None
    assert f.reason == "seen again after fix"


def test_unconfirmed_stays_unconfirmed(register: Findings) -> None:
    """Unconfirmed stays unconfirmed when seen again."""
    r = rec()
    fid, _ = register.record(r)
    register.set_status(fid, "unconfirmed")
    r2 = rec(title="New title")
    fid2, new2 = register.record(r2)
    assert new2 is False
    assert fid2 == fid
    f = register.get(fid)
    assert f.status == "unconfirmed"


def test_one_row_per_fingerprint(register: Findings) -> None:
    """Exactly one row per fingerprint after recording the same record three times."""
    r = rec()
    register.record(r)
    register.record(r)
    register.record(r)
    count = register.conn.execute(
        "SELECT COUNT(*) FROM findings WHERE repo = ? AND fingerprint = ?",
        (r.repo, r.fingerprint),
    ).fetchone()[0]
    assert count == 1
