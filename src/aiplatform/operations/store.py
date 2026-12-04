"""``ops.db``: the scheduler's own state (spec 12.5, 23.x).

Two tables: ``job_state`` (the Owner's pause and moved start time per job) and ``runs`` (every
run and skip with its outcome). The scheduler is the only writer.
"""

import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS job_state (
  id TEXT PRIMARY KEY, paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)), at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, due_at TEXT NOT NULL, started_at TEXT,
  ended_at TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('running','ok','failed','skipped')),
  detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS runs_job ON runs (job_id, id);
"""


@dataclass(frozen=True)
class Run:
    """One row of ``runs``."""

    id: int
    job_id: str
    due_at: str
    started_at: str | None
    ended_at: str | None
    outcome: str
    detail: str


class OpsStore:
    """Thread-safe access to ``ops.db``."""

    def __init__(self, path: Path | str) -> None:
        """Open (and create) the database at ``path``; ``:memory:`` for tests."""
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def paused(self, job_id: str) -> bool:
        """Whether the Owner paused the job."""
        row = self.db.execute("SELECT paused FROM job_state WHERE id = ?", (job_id,)).fetchone()
        return bool(row and row[0])

    def moved_to(self, job_id: str) -> str | None:
        """The start time the Owner moved the job to, if any."""
        row = self.db.execute("SELECT at FROM job_state WHERE id = ?", (job_id,)).fetchone()
        return str(row[0]) if row and row[0] else None

    def set_paused(self, job_id: str, paused: bool) -> None:
        """Pause or resume a job."""
        with self._lock:
            self.db.execute(
                "INSERT INTO job_state (id, paused) VALUES (?, ?) "
                "ON CONFLICT (id) DO UPDATE SET paused = excluded.paused",
                (job_id, int(paused)),
            )

    def set_time(self, job_id: str, at: str) -> None:
        """Keep the job's new start time."""
        with self._lock:
            self.db.execute(
                "INSERT INTO job_state (id, at) VALUES (?, ?) "
                "ON CONFLICT (id) DO UPDATE SET at = excluded.at",
                (job_id, at),
            )

    def add_run(self, job_id: str, due_at: str, outcome: str, **times: str) -> int:
        """Record a run (or a skip) and return its id."""
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO runs (job_id, due_at, started_at, ended_at, outcome, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    due_at,
                    times.get("started_at"),
                    times.get("ended_at"),
                    outcome,
                    times.get("detail", ""),
                ),
            )
            return int(cur.lastrowid or 0)

    def finish_run(self, run_id: int, outcome: str, ended_at: str, detail: str) -> None:
        """Close a running row."""
        with self._lock:
            self.db.execute(
                "UPDATE runs SET outcome = ?, ended_at = ?, detail = ? WHERE id = ?",
                (outcome, ended_at, detail, run_id),
            )

    def runs(self, job_id: str | None = None, limit: int = 20) -> list[Run]:
        """Newest runs first, for one job or all."""
        query = "SELECT id, job_id, due_at, started_at, ended_at, outcome, detail FROM runs"
        args: tuple[object, ...] = ()
        if job_id is not None:
            query += " WHERE job_id = ?"
            args = (job_id,)
        rows = self.db.execute(f"{query} ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        return [Run(*row) for row in rows]

    def last_run(self, job_id: str) -> Run | None:
        """The job's newest run or skip."""
        found = self.runs(job_id, 1)
        return found[0] if found else None
