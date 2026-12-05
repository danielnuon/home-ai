"""Test the daily brief job's file step (spec 20.13)."""

import datetime as dt
import json
import sqlite3
from pathlib import Path

import pytest

from aiplatform.personal import brief_job
from aiplatform.personal.brief import Brief, Group, Item
from aiplatform.personal.brief_render import plain_lines, render, summary
from aiplatform.personal.store import Records, migrate

TODAY = dt.date(2026, 12, 5)


def make_db(path: Path) -> None:
    """Create personal.db at ``path`` with principal Me and one case due today."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    migrate(conn)
    records = Records(conn)
    records.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    records.insert(
        "cases",
        {
            "domain": "legal",
            "principal": "me",
            "status": "open",
            "title": "File the form",
            "due": "2026-12-05T00:00:00Z",
            "source": "owner",
            "created": "2026-11-01T00:00:00Z",
            "updated": "2026-11-01T00:00:00Z",
        },
        actor="t",
    )
    conn.commit()
    conn.close()


def full_brief() -> Brief:
    """A brief for Mom with one item in every section, plus one approval, thread and held item."""
    mom = Group(
        "mom",
        "Mom",
        agenda=(Item("Dentist", "2026-12-05T09:30:00", "ev1"),),
        due_cases=(Item("Renew  ID\ncard", "2026-12-05T00:00:00Z", "c1"),),
        obligations=(Item("Refill", "2026-12-09", "o1"),),
        bills=(Item("Water bill", "2026-12-20", "b1", "finance"),),
        nudges=(Item("Reply to Ann", None, "c2"),),
    )
    return Brief(
        "2026-12-05",
        False,
        (mom,),
        approvals=(Item("Pay the plumber", None, "AP-1"),),
        threads=(Item("Fix the gutter", None, "T-1"),),
        held=(Item("Late email", "2026-12-04T23:10:00Z", "m1"),),
    )


def test_empty_brief_plain_lines_and_summary() -> None:
    """plain_lines of an empty brief is [] and summary is 'Nothing due'."""
    brief = Brief("2026-12-05", False, ())
    assert plain_lines(brief) == []
    assert summary(brief) == "Nothing due"


def test_full_brief_plain_lines() -> None:
    """plain_lines(full_brief()) equals the expected list."""
    expected = [
        "Mom · Agenda: Dentist (2026-12-05)",
        "Mom · Due: Renew ID card (2026-12-05)",
        "Mom · Bill: Water bill (2026-12-20)",
        "Mom · Next 7 days: Refill (2026-12-09)",
        "Mom · Waiting on you: Reply to Ann",
        "Approval: Pay the plumber",
        "Thread: Fix the gutter",
        "Held: Late email (2026-12-04)",
    ]
    assert plain_lines(full_brief()) == expected


def test_full_brief_summary() -> None:
    """summary(full_brief()) is the expected string."""
    assert (
        summary(full_brief()) == "1 due · 1 bill · 1 event · 1 coming up · 1 waiting · 1 approval"
    )


def test_plurals() -> None:
    """A brief with multiple items per section gives pluralised summary."""
    mom = Group(
        "mom",
        "Mom",
        agenda=(Item("A1", "2026-12-05T09:00", "e1"), Item("A2", "2026-12-05T10:00", "e2")),
        due_cases=(
            Item("D1", "2026-12-05T00:00:00Z", "c1"),
            Item("D2", "2026-12-05T00:00:00Z", "c2"),
        ),
        bills=(
            Item("B1", "2026-12-20", "b1", "finance"),
            Item("B2", "2026-12-21", "b2", "finance"),
        ),
        obligations=(Item("O1", None, "o1"), Item("O2", None, "o2")),
        nudges=(Item("N1", None, "n1"), Item("N2", None, "n2")),
    )
    brief = Brief(
        "2026-12-05",
        False,
        (mom,),
        approvals=(Item("P1", None, "AP-1"), Item("P2", None, "AP-2")),
    )
    expected = "2 due · 2 bills · 2 events · 2 coming up · 2 waiting · 2 approvals"
    assert summary(brief) == expected


def test_write_brief(tmp_path: Path) -> None:
    """write_brief returns the JSON path and writes correct JSON and MD."""
    folder = tmp_path / "briefs"
    result = brief_job.write_brief(full_brief(), folder)
    assert result == folder / "daily-2026-12-05.json"
    data = json.loads(result.read_text())
    assert data["id"] == "daily-2026-12-05"
    assert data["kind"] == "daily"
    assert data["date"] == "2026-12-05"
    assert data["summary"] == summary(full_brief())
    assert data["items"] == plain_lines(full_brief())
    assert data["brief"]["date"] == "2026-12-05"
    md_path = result.with_suffix(".md")
    assert md_path.read_text() == render(full_brief())
    for p in folder.iterdir():
        assert not p.name.endswith(".tmp")


def test_write_brief_permissions(tmp_path: Path) -> None:
    """Permissions after write_brief: 0o640 for files, 0o750 for folder."""
    folder = tmp_path / "briefs"
    brief_job.write_brief(full_brief(), folder)
    json_path = folder / "daily-2026-12-05.json"
    md_path = json_path.with_suffix(".md")
    assert folder.stat().st_mode & 0o777 == 0o750
    assert json_path.stat().st_mode & 0o777 == 0o640
    assert md_path.stat().st_mode & 0o777 == 0o640


def test_run_daily_missing_db(tmp_path: Path) -> None:
    """run_daily with missing db returns 'Nothing due' and does not create the db."""
    db = tmp_path / "missing.db"
    assert not db.exists()
    result = brief_job.run_daily(TODAY, db=db, folder=tmp_path / "b")
    assert result == "brief for 2026-12-05: Nothing due"
    assert not db.exists()


def test_run_daily_with_db(tmp_path: Path) -> None:
    """run_daily with existing db returns correct summary and db bytes unchanged."""
    db = tmp_path / "p.db"
    make_db(db)
    before = db.read_bytes()
    result = brief_job.run_daily(TODAY, db=db, folder=tmp_path / "b")
    assert result == "brief for 2026-12-05: 1 due"
    after = db.read_bytes()
    assert before == after


def test_open_read_only(tmp_path: Path) -> None:
    """open_read_only on a make_db file raises on write."""
    db = tmp_path / "test.db"
    make_db(db)
    records = brief_job.open_read_only(db)
    with pytest.raises(sqlite3.OperationalError):
        records.conn.execute("DELETE FROM cases")
    records.conn.close()


def test_recent(tmp_path: Path) -> None:
    """Recent returns newest briefs, skips bad files, and handles missing folder."""
    folder = tmp_path / "briefs"
    for d in ("2026-12-03", "2026-12-04", "2026-12-05"):
        brief = Brief(d, False, ())
        brief_job.write_brief(brief, folder)
    result = brief_job.recent(folder, keep=2)
    assert len(result) == 2
    assert [r["date"] for r in result] == ["2026-12-05", "2026-12-04"]
    for r in result:
        assert set(r.keys()) == {"id", "kind", "date", "summary", "items"}
    bad = folder / "daily-2026-12-06.json"
    bad.write_text("not json")
    result3 = brief_job.recent(folder, keep=3)
    assert [r["date"] for r in result3] == ["2026-12-05", "2026-12-04", "2026-12-03"]
    assert brief_job.recent(tmp_path / "none") == []
