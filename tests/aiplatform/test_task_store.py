"""Task store: the tasks.db schema with threads and sessions (spec 23.1, 15.8)."""

import sqlite3
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.task_store.schema import MIGRATIONS
from aiplatform.task_store.store import SchemaTooNewError, backup, migrate, open_store

NOW = "2026-12-03T21:00:00Z"


@pytest.fixture
def db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """A migrated store with one case thread."""
    conn = open_store(tmp_path / "tasks.db")
    conn.execute(
        "INSERT INTO threads (id, kind, lead, data_class, created, last_activity) "
        "VALUES ('T-1', 'case', 'atlas', 'internal', ?, ?)",
        (NOW, NOW),
    )
    yield conn
    conn.close()


def _lead(conn: sqlite3.Connection, session_id: str, state: str = "running") -> None:
    conn.execute(
        "INSERT INTO sessions (id, thread_id, kind, employee, state, started) "
        "VALUES (?, 'T-1', 'lead', 'atlas', ?, ?)",
        (session_id, state, NOW),
    )


def test_a_new_store_is_at_the_latest_version_in_wal_mode(db: sqlite3.Connection) -> None:
    """23.1: migrations run once and are recorded; WAL lets the engine write while others read."""
    assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert migrate(db) == len(MIGRATIONS)


def test_every_table_in_23_1_and_the_tasks_db_tables_in_23_7_exist(db: sqlite3.Connection) -> None:
    """23.1, 23.7: the tables the engine, Brain and Discord read from."""
    names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    assert names >= {
        "ideas", "assumptions", "work_items", "stages", "gates", "tasks", "review_requests",
        "findings", "runs", "owner_commands", "agent_tokens", "threads", "sessions",
        "thread_events", "routes", "interventions", "employee_metrics", "reviews",
        "status_cards", "decisions",
    }  # fmt: skip


def test_a_thread_has_at_most_one_open_lead_session(db: sqlite3.Connection) -> None:
    """15.8.1: a second lead session on a busy thread is refused; after it ends, one may start."""
    _lead(db, "S-1")

    with pytest.raises(sqlite3.IntegrityError):
        _lead(db, "S-2")
    db.execute(
        "UPDATE sessions SET state='ended', end_reason='completed', ended=? WHERE id='S-1'", (NOW,)
    )
    _lead(db, "S-2")


@pytest.mark.parametrize(
    ("columns", "values"),
    [
        ("kind, state", "'sub_agent', 'running'"),  # a sub-agent needs a task
        ("kind, state", "'lead', 'waiting'"),  # waiting must name what it waits on
        ("kind, state", "'lead', 'paused'"),  # paused must name who paused it
        ("kind, state", "'lead', 'ended'"),  # ended must say why and when
        ("kind, state", "'lead', 'thinking'"),  # not a state in 15.8.2
        ("kind, state, blocked_code", "'lead', 'blocked', 'bored'"),  # not a code in 15.8.4
    ],
)
def test_session_rows_outside_15_8_2_are_refused(
    db: sqlite3.Connection, columns: str, values: str
) -> None:
    """15.8.2: the state machine's vocabulary and its required companions are enforced."""
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            f"INSERT INTO sessions (id, thread_id, employee, started, {columns}) "
            f"VALUES ('S-9', 'T-1', 'probe', '{NOW}', {values})"
        )


def test_a_session_belongs_to_a_thread_or_a_scheduled_run_not_both(
    db: sqlite3.Connection,
) -> None:
    """15.8.1: scheduled work is not a thread; its sessions belong to the job's run."""
    db.execute("INSERT INTO runs (id, job_id, started) VALUES ('R-1', 'daily_brief', ?)", (NOW,))
    db.execute(
        "INSERT INTO sessions (id, run_id, kind, employee, state, started) "
        "VALUES ('S-3', 'R-1', 'lead', 'atlas', 'running', ?)",
        (NOW,),
    )
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO sessions (id, thread_id, run_id, kind, employee, state, started) "
            "VALUES ('S-4', 'T-1', 'R-1', 'lead', 'atlas', 'running', ?)",
            (NOW,),
        )


def test_a_blocked_thread_must_carry_its_code(db: sqlite3.Connection) -> None:
    """15.8.4: "blocked" always says why, so the Owner sees who can unblock it."""
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE threads SET state='blocked' WHERE id='T-1'")
    db.execute("UPDATE threads SET state='blocked', blocked_code='budget' WHERE id='T-1'")


def test_foreign_keys_are_enforced(db: sqlite3.Connection) -> None:
    """23.1: a session cannot point at a thread that does not exist."""
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO sessions (id, thread_id, kind, employee, state, started) "
            "VALUES ('S-5', 'T-404', 'lead', 'atlas', 'running', ?)",
            (NOW,),
        )


def test_newer_schemas_are_refused(tmp_path: Path) -> None:
    """23.1: code never guesses at a schema newer than it knows."""
    conn = open_store(tmp_path / "tasks.db")
    conn.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")

    with pytest.raises(SchemaTooNewError):
        migrate(conn)
    conn.close()


def test_an_online_backup_taken_mid_write_restores_consistent(
    db: sqlite3.Connection, tmp_path: Path
) -> None:
    """13.1, 27.3 R-16: a backup taken while the engine writes opens clean and self-consistent."""
    stop, warmed_up = threading.Event(), threading.Event()
    commits = [0]

    def write() -> None:
        writer = sqlite3.connect(tmp_path / "tasks.db", isolation_level=None)
        while not stop.is_set():
            writer.execute("BEGIN")
            writer.execute(
                "INSERT INTO thread_events (thread_id, to_state, cause, actor, time) "
                "VALUES ('T-1', 'working', 'test', 'engine', ?)",
                (NOW,),
            )
            writer.execute("UPDATE threads SET reopen_count = reopen_count + 1 WHERE id = 'T-1'")
            writer.execute("COMMIT")
            commits[0] += 1
            if commits[0] == 50:
                warmed_up.set()
        writer.close()

    thread = threading.Thread(target=write)
    thread.start()
    try:
        assert warmed_up.wait(10)
        backup(db, tmp_path / "copy.db")
        at_backup = commits[0]
        while commits[0] < at_backup + 50:
            time.sleep(0.01)
    finally:
        stop.set()
        thread.join()

    copy = sqlite3.connect(tmp_path / "copy.db")
    assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    events = copy.execute("SELECT count(*) FROM thread_events").fetchone()[0]
    assert copy.execute("SELECT reopen_count FROM threads").fetchone()[0] == events
    assert 50 <= events < commits[0]
    copy.close()


def test_the_store_file_is_private(tmp_path: Path) -> None:
    """5.5: tasks.db is readable by aitools only."""
    open_store(tmp_path / "tasks.db").close()

    assert (tmp_path / "tasks.db").stat().st_mode & 0o777 == 0o600
