"""Tests for Findings.import_scan and the _record helper."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pytest

from aiplatform.maintenance.findings import (
    FindingError,
    Findings,
    parse_record,
)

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


def _make_register(clock_dt: datetime) -> Findings:
    """A Findings over an in-memory tasks.db with a fixed clock."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    return Findings(conn, clock=lambda: clock_dt)


def _rec(repo: str = "demo", **changes: object):
    """A parsed record: GOOD with changes."""
    return parse_record(json.dumps(GOOD | changes), repo)


def _count(conn: sqlite3.Connection, repo: str) -> int:
    return conn.execute("SELECT COUNT(*) AS c FROM findings WHERE repo = ?", (repo,)).fetchone()[
        "c"
    ]


def _clock_list():
    """Return a mutable clock that can be set to different times."""
    times: list[datetime] = []

    def clock() -> datetime:
        return times[-1] if times else datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def set_time(dt: datetime) -> None:
        times.clear()
        times.append(dt)

    return clock, set_time


# -- stale scan: same scan again, older scan --


def test_same_scan_twice_returns_false() -> None:
    """Two findings go in with first_seen and last_seen equal to the scan's time.
    The same scan again returns False and changes no row.
    """
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r2 = _rec("demo", rule="ruff:E501", location="src/b.py:2")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    result = reg.import_scan("demo", [r1, r2], scanned, complete=True)
    assert result is True
    first_count = _count(reg.conn, "demo")

    result2 = reg.import_scan("demo", [r1, r2], scanned, complete=True)
    assert result2 is False
    assert _count(reg.conn, "demo") == first_count


def test_older_scan_returns_false() -> None:
    """An older scan returns False."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1], scanned, complete=True)

    older = datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
    result = reg.import_scan("demo", [r1], older, complete=True)
    assert result is False


# -- complete scan without one finding: fixed, other open --


def test_complete_scan_closes_unseen() -> None:
    """A later complete scan without one of them: that one is fixed with the reason,
    the other is open.
    """
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r2 = _rec("demo", rule="ruff:E501", location="src/b.py:2")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1, r2], scanned, complete=True)

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1], later, complete=True)

    findings = reg.register("demo")
    f1 = next(f for f in findings if f.fingerprint == r1.fingerprint)
    f2 = next(f for f in findings if f.fingerprint == r2.fingerprint)
    assert f1.status == "open"
    assert f2.status == "fixed"
    assert f2.reason == "not in the scan of 2026-01-02"
    assert f2.link is None


# -- reopen after fix --


def test_reopen_after_fix() -> None:
    """A third scan that has it again: open, 'seen again after fix'."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1], scanned, complete=True)

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [], later, complete=True)

    set_time(datetime(2026, 1, 3, 12, 0, tzinfo=UTC))
    third = datetime(2026, 1, 3, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1], third, complete=True)

    findings = reg.register("demo")
    f1 = next(f for f in findings if f.fingerprint == r1.fingerprint)
    assert f1.status == "open"
    assert f1.reason == "seen again after fix"


# -- incomplete scan closes nothing --


def test_incomplete_scan_closes_nothing() -> None:
    """The same later scan with complete=False closes nothing."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r2 = _rec("demo", rule="ruff:E501", location="src/b.py:2")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1, r2], scanned, complete=True)

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [r1], later, complete=False)

    findings = reg.register("demo")
    f2 = next(f for f in findings if f.fingerprint == r2.fingerprint)
    assert f2.status == "open"


# -- other statuses stay, unconfirmed closes --


def test_other_statuses_and_unconfirmed() -> None:
    """wont-fix, proposed and fix-in-review findings that are not seen keep their
    status. An unconfirmed one is closed. Another repo's findings stay.
    """
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    # Add findings with different statuses via the register
    r_wf = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg.import_scan("demo", [r_wf], datetime(2026, 1, 1, 12, 0, tzinfo=UTC), complete=True)
    wf_id = reg.conn.execute(
        "SELECT id FROM findings WHERE repo = ? AND fingerprint = ?",
        ("demo", r_wf.fingerprint),
    ).fetchone()["id"]
    reg.set_status(wf_id, "wont-fix", reason="won't fix")

    r_prop = _rec("demo", rule="ruff:E501", location="src/b.py:2")
    set_time(datetime(2026, 1, 1, 13, 0, tzinfo=UTC))
    reg.import_scan("demo", [r_prop], datetime(2026, 1, 1, 13, 0, tzinfo=UTC), complete=True)
    prop_id = reg.conn.execute(
        "SELECT id FROM findings WHERE repo = ? AND fingerprint = ?",
        ("demo", r_prop.fingerprint),
    ).fetchone()["id"]
    reg.set_status(prop_id, "proposed", link="WI-ABCDEF")

    r_fir = _rec("demo", rule="ruff:E731", location="src/c.py:3")
    set_time(datetime(2026, 1, 1, 14, 0, tzinfo=UTC))
    reg.import_scan("demo", [r_fir], datetime(2026, 1, 1, 14, 0, tzinfo=UTC), complete=True)
    fir_id = reg.conn.execute(
        "SELECT id FROM findings WHERE repo = ? AND fingerprint = ?",
        ("demo", r_fir.fingerprint),
    ).fetchone()["id"]
    reg.set_status(fir_id, "fix-in-review", link="RR-ABCDEF")

    r_uc = _rec("demo", rule="ruff:F841", location="src/d.py:4")
    set_time(datetime(2026, 1, 1, 15, 0, tzinfo=UTC))
    reg.import_scan("demo", [r_uc], datetime(2026, 1, 1, 15, 0, tzinfo=UTC), complete=True)
    uc_id = reg.conn.execute(
        "SELECT id FROM findings WHERE repo = ? AND fingerprint = ?",
        ("demo", r_uc.fingerprint),
    ).fetchone()["id"]
    reg.set_status(uc_id, "unconfirmed")

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [], later, complete=True)

    findings = reg.register("demo")
    by_fp = {f.fingerprint: f for f in findings}

    assert by_fp[r_wf.fingerprint].status == "wont-fix"
    assert by_fp[r_prop.fingerprint].status == "proposed"
    assert by_fp[r_fir.fingerprint].status == "fix-in-review"
    assert by_fp[r_uc.fingerprint].status == "fixed"
    assert by_fp[r_uc.fingerprint].reason == "not in the scan of 2026-01-02"


# -- another repo's findings stay --


def test_another_repo_findings_stay() -> None:
    """Another repo's findings stay."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r_demo = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r_other = _rec("other", rule="ruff:E501", location="src/b.py:2")
    reg.import_scan("demo", [r_demo], datetime(2026, 1, 1, 12, 0, tzinfo=UTC), complete=True)
    reg.import_scan("other", [r_other], datetime(2026, 1, 1, 12, 0, tzinfo=UTC), complete=True)

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [], later, complete=True)

    other_findings = reg.register("other")
    assert len(other_findings) == 1
    assert other_findings[0].status == "open"


# -- complete scan without records closes every open finding --


def test_empty_scan_closes_all() -> None:
    """A complete scan without records closes every open finding."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r2 = _rec("demo", rule="ruff:E501", location="src/b.py:2")
    reg.import_scan("demo", [r1, r2], datetime(2026, 1, 1, 12, 0, tzinfo=UTC), complete=True)

    set_time(datetime(2026, 1, 2, 12, 0, tzinfo=UTC))
    later = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    reg.import_scan("demo", [], later, complete=True)

    findings = reg.register("demo")
    assert all(f.status == "fixed" for f in findings)


# -- FindingError for another repo --


def test_another_repo_raises() -> None:
    """A record of another repo as the last item: FindingError, and no row changed."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r_other = _rec("other", rule="ruff:E501", location="src/b.py:2")
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    with pytest.raises(FindingError):
        reg.import_scan("demo", [r1, r_other], scanned, complete=True)

    # No rows should have been added (rolled back)
    assert _count(reg.conn, "demo") == 0


# -- naive time raises --


def test_naive_time_raises() -> None:
    """A naive time: FindingError."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    naive = datetime(2026, 1, 1, 12, 0)

    with pytest.raises(FindingError):
        reg.import_scan("demo", [r1], naive, complete=True)


# -- too far in future raises --


def test_future_time_raises() -> None:
    """One two hours ahead: FindingError."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    too_far = datetime(2026, 1, 1, 14, 1, tzinfo=UTC)

    with pytest.raises(FindingError):
        reg.import_scan("demo", [r1], too_far, complete=True)


# -- timezone offset stored in UTC --


def test_tz_offset_stored_in_utc() -> None:
    """A scan time with the offset -08:00 is stored in UTC."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 2, 4, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    tz_8 = timezone(timedelta(hours=-8))
    scanned = datetime(2026, 1, 1, 12, 0, tzinfo=tz_8)

    reg.import_scan("demo", [r1], scanned, complete=True)

    findings = reg.register("demo")
    assert len(findings) == 1
    # The last_seen should be in UTC: 20:00 UTC
    assert findings[0].last_seen == "2026-01-01T20:00:00+00:00"


# -- repeated fingerprints make one row --


def test_repeated_fingerprints_one_row() -> None:
    """Repeated fingerprints in one scan make one row."""
    clock, set_time = _clock_list()
    set_time(datetime(2026, 1, 1, 12, 0, tzinfo=UTC))
    reg = Findings(sqlite3.connect(":memory:", isolation_level=None), clock=clock)

    r1 = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r1_dup = _rec("demo", rule="ruff:F401", location="src/a.py:1")
    r2 = _rec("demo", rule="ruff:E501", location="src/b.py:2")

    reg.import_scan(
        "demo", [r1, r1_dup, r2], datetime(2026, 1, 1, 12, 0, tzinfo=UTC), complete=True
    )

    findings = reg.register("demo")
    assert len(findings) == 2
