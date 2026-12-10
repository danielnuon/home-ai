"""Tests for thread_items and gather in brief_inputs (spec 15.8.9, decision 231)."""

import sqlite3

import pytest

from aiplatform.personal.brief import Item
from aiplatform.personal.brief_inputs import GATE_DOWN, TASKS_DOWN, Sources, gather, thread_items
from aiplatform.task_store.store import migrate


def db(*rows: tuple[str, str | None, str, str | None, str, int]) -> sqlite3.Connection:
    """rows: (id, title, state, blocked_code, last_activity, temporary)."""
    conn = sqlite3.connect(":memory:")
    migrate(conn)
    for tid, title, state, code, last, temp in rows:
        conn.execute(
            "INSERT INTO threads (id, kind, lead, data_class, created, last_activity, state,"
            " blocked_code, title, temporary) VALUES (?, 'conversation', 'atlas', 'internal',"
            " ?, ?, ?, ?, ?, ?)",
            (tid, last, last, state, code, title, temp),
        )
    conn.row_factory = sqlite3.Row
    return conn


# --- thread_items tests ---


def test_empty_table():
    """Empty table gives ()."""
    conn = db()
    assert thread_items(conn) == ()


def test_needs_owner():
    """A needs_owner row gives the expected Item."""
    conn = db(
        ("TH-1", "Pay rent", "needs_owner", None, "2026-12-09T10:00:00+00:00", 0),
    )
    assert thread_items(conn) == (
        Item("Pay rent · needs you", "2026-12-09T10:00:00+00:00", "TH-1", ""),
    )


def test_blocked_with_code():
    """A blocked row with blocked_code adds the code to the title."""
    conn = db(
        ("TH-2", "Fix CI", "blocked", "rework_limit", "2026-12-09T10:00:00+00:00", 0),
    )
    assert thread_items(conn) == (
        Item("Fix CI · blocked (rework limit)", "2026-12-09T10:00:00+00:00", "TH-2", ""),
    )


@pytest.mark.parametrize("title", [None, ""])
def test_title_none_or_empty_uses_id(title):
    """Title None and title '' both use the id."""
    conn = db(
        ("TH-3", title, "needs_owner", None, "2026-12-09T10:00:00+00:00", 0),
    )
    assert thread_items(conn) == (
        Item("TH-3 · needs you", "2026-12-09T10:00:00+00:00", "TH-3", ""),
    )


def test_excluded_states_and_temporary():
    """States working, idle, waiting, paused, review_ready, and temporary=1 are excluded."""
    conn = db(
        ("TH-4", "Working", "working", None, "2026-12-09T10:00:00+00:00", 0),
        ("TH-5", "Idle", "idle", None, "2026-12-09T10:00:00+00:00", 0),
        ("TH-6", "Waiting", "waiting", None, "2026-12-09T10:00:00+00:00", 0),
        ("TH-7", "Paused", "paused", None, "2026-12-09T10:00:00+00:00", 0),
        ("TH-8", "Review", "review_ready", None, "2026-12-09T10:00:00+00:00", 0),
        ("TH-9", "Temp", "needs_owner", None, "2026-12-09T10:00:00+00:00", 1),
    )
    assert thread_items(conn) == ()


def test_order():
    """Blocked rows first, then needs_owner; within each, oldest last_activity first."""
    conn = db(
        ("TH-A", "A", "needs_owner", None, "2026-12-09T12:00:00+00:00", 0),
        ("TH-B", "B", "blocked", "rework_limit", "2026-12-09T11:00:00+00:00", 0),
        ("TH-C", "C", "blocked", "rework_limit", "2026-12-09T10:00:00+00:00", 0),
        ("TH-D", "D", "needs_owner", None, "2026-12-09T09:00:00+00:00", 0),
    )
    result = thread_items(conn)
    assert len(result) == 4
    assert result[0].ref == "TH-C"
    assert result[1].ref == "TH-B"
    assert result[2].ref == "TH-D"
    assert result[3].ref == "TH-A"


# --- gather tests ---


def test_gather_no_sources():
    """Sources(gate=None, tasks_db=None) gives Inputs with empty approvals, threads, and away."""
    today = __import__("datetime").date(2026, 12, 10)
    result = gather(today, Sources(gate=None, tasks_db=None))
    assert result.approvals == ()
    assert result.threads == ()
    assert result.away is False


def test_gather_away_on():
    """A fake gate with away_mode='on' gives away=True."""
    today = __import__("datetime").date(2026, 12, 10)

    def gate(op):
        return {"pending": [], "settings": {"away_mode": "on"}}[op]

    result = gather(today, Sources(gate=gate, tasks_db=None))
    assert result.away is True


def test_gather_away_off():
    """A fake gate with away_mode='off' gives away=False."""
    today = __import__("datetime").date(2026, 12, 10)

    def gate(op):
        return {"pending": [], "settings": {"away_mode": "off"}}[op]

    result = gather(today, Sources(gate=gate, tasks_db=None))
    assert result.away is False


def test_gather_gate_down():
    """A gate that raises RuntimeError('down') gives approvals == (GATE_DOWN,) and away=False."""
    today = __import__("datetime").date(2026, 12, 10)

    def gate(op):
        raise RuntimeError("down")

    result = gather(today, Sources(gate=gate, tasks_db=None))
    assert result.approvals == (GATE_DOWN,)
    assert result.away is False


def test_gather_tasks_db_missing(tmp_path):
    """A tasks_db path that does not exist gives threads == () and the file is still absent."""
    today = __import__("datetime").date(2026, 12, 10)
    path = tmp_path / "tasks.db"
    assert not path.exists()
    result = gather(today, Sources(gate=None, tasks_db=path))
    assert result.threads == ()
    assert not path.exists()


def test_gather_tasks_db_corrupt(tmp_path):
    """A file written with 'not a database' gives threads == (TASKS_DOWN,)."""
    today = __import__("datetime").date(2026, 12, 10)
    path = tmp_path / "tasks.db"
    path.write_bytes(b"not a database")
    before = path.read_bytes()
    result = gather(today, Sources(gate=None, tasks_db=path))
    assert result.threads == (TASKS_DOWN,)
    assert path.read_bytes() == before


def test_gather_tasks_db_real(tmp_path):
    """A real file with one needs_owner row: gather lists it."""
    today = __import__("datetime").date(2026, 12, 10)
    path = tmp_path / "tasks.db"
    conn = sqlite3.connect(str(path))
    migrate(conn)
    conn.execute(
        "INSERT INTO threads (id, kind, lead, data_class, created, last_activity, state,"
        " blocked_code, title, temporary) VALUES (?, 'conversation', 'atlas', 'internal',"
        " ?, ?, ?, ?, ?, ?)",
        (
            "TH-10",
            "2026-12-09T10:00:00+00:00",
            "2026-12-09T10:00:00+00:00",
            "needs_owner",
            None,
            "Test thread",
            0,
        ),
    )
    conn.commit()
    conn.close()

    result = gather(today, Sources(gate=None, tasks_db=path))
    assert len(result.threads) == 1
    assert result.threads[0].title == "Test thread · needs you"
    assert result.threads[0].ref == "TH-10"
