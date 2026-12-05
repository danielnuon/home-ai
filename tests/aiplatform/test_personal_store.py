"""Tests for personal.db records, history and undo (spec 20.12, 23.5)."""

import sqlite3
import stat
from pathlib import Path

import pytest

from aiplatform.personal.store import (
    RecordError,
    Records,
    SchemaTooNewError,
    UndoConflictError,
    migrate,
    open_store,
)


@pytest.fixture
def records(tmp_path: Path) -> Records:
    """A fresh store with the Owner and one parent as principals."""
    r = Records(open_store(tmp_path / "personal.db"), clock=lambda: "2026-12-05T08:00:00Z")
    r.insert(
        "principals", {"id": "me", "display_name": "Me", "relationship": "self"}, actor="owner"
    )
    r.insert(
        "principals", {"id": "mom", "display_name": "Mom", "relationship": "parent"}, actor="owner"
    )
    return r


def new_case(r: Records, actor: str = "PO-2", principal: str = "me") -> str:
    """Add an open case and return its id."""
    values = {
        "domain": "home",
        "principal": principal,
        "title": "Fix the sink",
        "source": "owner",
        "created": "2026-12-05T08:00:00Z",
        "updated": "2026-12-05T08:00:00Z",
    }
    return r.insert("cases", values, actor=actor)


def test_open_store_creates_file_with_mode_600(tmp_path: Path) -> None:
    """open_store creates the file with mode 0o600."""
    path = tmp_path / "personal.db"
    open_store(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_open_store_journal_mode_wal(tmp_path: Path) -> None:
    """PRAGMA journal_mode returns 'wal'."""
    path = tmp_path / "personal.db"
    conn = open_store(path)
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_migrate_schema_too_new(tmp_path: Path) -> None:
    """Migrate on a connection whose PRAGMA user_version was set to 99 raises SchemaTooNewError."""
    conn = sqlite3.connect(tmp_path / "x.db")
    conn.execute("PRAGMA user_version = 99")
    with pytest.raises(SchemaTooNewError):
        migrate(conn)


def test_case_default_status_and_assignee(records: Records) -> None:
    """A case is stored with status 'open' and assignee 'owner' by default."""
    cid = new_case(records)
    case = records.get("cases", cid)
    assert case is not None
    assert case["status"] == "open"
    assert case["assignee"] == "owner"


def test_case_principal_nobody_raises(records: Records) -> None:
    """A case whose principal is 'nobody' raises sqlite3.IntegrityError (foreign key)."""
    with pytest.raises(sqlite3.IntegrityError):
        new_case(records, principal="nobody")


def test_second_self_principal_raises(records: Records) -> None:
    """A second principal with relationship 'self' raises sqlite3.IntegrityError (one Owner)."""
    with pytest.raises(sqlite3.IntegrityError):
        records.insert(
            "principals",
            {"id": "other", "display_name": "Other", "relationship": "self"},
            actor="owner",
        )


def test_case_status_lost_raises(records: Records) -> None:
    """A case with status 'lost' raises sqlite3.IntegrityError (CHECK)."""
    cid = new_case(records)
    with pytest.raises(sqlite3.IntegrityError):
        records.update("cases", cid, {"status": "lost"}, actor="PO-2")


def test_insert_and_update_errors(records: Records) -> None:
    """Insert into untracked tables and bogus columns raise RecordError; update errors too."""
    with pytest.raises(RecordError):
        records.insert("memory_events", {"id": "x"}, actor="PO-2")
    with pytest.raises(RecordError):
        records.insert("bogus", {"id": "x"}, actor="PO-2")
    with pytest.raises(RecordError):
        records.insert("cases", {"principal": "me", "colour": "blue"}, actor="PO-2")
    cid = new_case(records)
    with pytest.raises(RecordError, match="id cannot change"):
        records.update("cases", cid, {"id": "x"}, actor="PO-2")
    with pytest.raises(RecordError):
        records.update("cases", "nonexistent", {"title": "x"}, actor="PO-2")


def test_history_after_insert_update_delete(records: Records) -> None:
    """History has 3 rows after insert, update, delete with correct before/after/actor/time."""
    cid = new_case(records)
    records.update("cases", cid, {"status": "scheduled"}, actor="PO-2")
    records.delete("cases", cid, actor="PO-2")
    hist = records.history("cases", cid)
    assert len(hist) == 3
    assert hist[0]["before"] is None
    assert hist[0]["after"]["status"] == "open"
    assert hist[1]["before"]["status"] == "open"
    assert hist[1]["after"]["status"] == "scheduled"
    assert hist[2]["after"] is None
    assert hist[2]["before"]["status"] == "scheduled"
    for row in hist:
        assert row["actor"] == "PO-2"
        assert row["time"] == "2026-12-05T08:00:00Z"


def test_undo_update(records: Records) -> None:
    """Undo of an update returns a row with actor 'undo' and after['status'] == 'open'."""
    cid = new_case(records)
    records.update("cases", cid, {"status": "scheduled"}, actor="PO-2")
    result = records.undo_last()
    assert result is not None
    assert result["actor"] == "undo"
    assert result["after"]["status"] == "open"
    case = records.get("cases", cid)
    assert case is not None
    assert case["status"] == "open"
    hist = records.history("cases", cid)
    assert hist[1]["reverted_by"] == result["id"]


def test_undo_walks_back(records: Records) -> None:
    """A second undo_last removes the case; a third returns None."""
    cid = new_case(records)
    records.update("cases", cid, {"status": "scheduled"}, actor="PO-2")
    records.undo_last()
    records.undo_last()
    assert records.get("cases", cid) is None
    assert records.undo_last() is None


def test_undo_delete(records: Records) -> None:
    """Undo of a delete puts the record back unchanged."""
    cid = new_case(records)
    before = records.get("cases", cid)
    records.delete("cases", cid, actor="PO-2")
    records.undo_last()
    assert records.get("cases", cid) == before


def test_owner_edits_not_undone(records: Records) -> None:
    """The Owner's own edits are not undone."""
    new_case(records, actor="owner")
    assert records.undo_last() is None


def test_undo_conflict(records: Records) -> None:
    """Undo refuses to overwrite a later edit."""
    cid = new_case(records, actor="PO-2")
    records.update("cases", cid, {"title": "Fix the sink today"}, actor="owner")
    with pytest.raises(UndoConflictError):
        records.undo_last()
    case = records.get("cases", cid)
    assert case is not None
    assert case["title"] == "Fix the sink today"


def test_failed_write_no_history(records: Records) -> None:
    """A failed write leaves no history."""
    count = "SELECT count(*) FROM record_history"
    count_before = records.conn.execute(count).fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):
        new_case(records, principal="nobody")
    assert records.conn.execute(count).fetchone()[0] == count_before
