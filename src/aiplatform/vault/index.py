"""The per-class search index over vault notes (spec v2 section 7.3).

Each class has its own SQLite file (``_system/index-<class>.sqlite``), so a job cleared for one
class can only search that class. The index is rebuilt from the notes at any time and holds
nothing the notes don't: it is a cache, never a source of truth. Queue tasks vi1-vi3 write the
method bodies; the schema and its migration are here.
"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from aiplatform.vault.notes import Note

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    rel TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    area TEXT,
    status TEXT,
    due TEXT,
    next_action TEXT,
    lead_days INTEGER,
    priority INTEGER,
    updated TEXT,
    mtime REAL NOT NULL,
    body TEXT NOT NULL,
    digest TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tasks (
    rel TEXT NOT NULL REFERENCES notes(rel) ON DELETE CASCADE,
    line INTEGER NOT NULL,
    text TEXT NOT NULL,
    done INTEGER NOT NULL,
    PRIMARY KEY (rel, line)
);
CREATE TABLE IF NOT EXISTS problems (
    rel TEXT PRIMARY KEY,
    message TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(rel UNINDEXED, title, body);
"""
"""Tables: one row per note, its checklist tasks, notes that failed to parse, and FTS5."""

MAX_QUERY_TERMS = 8
MAX_RESULTS = 50


@dataclass(frozen=True)
class Hit:
    """One search result: the note's path, its title and a short snippet of the match."""

    rel: str
    title: str
    snippet: str


class Index:
    """One class's index on an open SQLite connection (``isolation_level=None``)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Use ``conn``, turning on foreign keys so a note's tasks go with it."""
        self.conn = conn
        conn.execute("PRAGMA foreign_keys = ON")

    def migrate(self) -> None:
        """Create the tables if missing; add digest column if absent."""
        self.conn.executescript(SCHEMA)
        cols = {row[1] for row in self.conn.execute("PRAGMA table_info(notes)").fetchall()}
        if "digest" not in cols:
            self.conn.execute("ALTER TABLE notes ADD COLUMN digest TEXT NOT NULL DEFAULT ''")

    def upsert(self, note: Note, body: str, mtime: float, digest: str = "") -> None:
        """Store a parsed note, replacing any earlier row, its tasks and its FTS row.

        Runs in one transaction (``BEGIN IMMEDIATE`` ... ``COMMIT``, ``ROLLBACK`` on any
        error). ``due`` and ``updated`` are stored with ``isoformat()``, ``done`` as 0 or 1.
        The note's row in ``problems`` is deleted (it parses now). The FTS row is deleted by
        ``rel`` and inserted again with the note's title and ``body``.

        Args:
            note: The parsed note.
            body: The note's body text (front matter removed), for full-text search.
            mtime: The file's modification time.
            digest: SHA-256 hex digest of the file bytes.
        """  # noqa: DOC501 DOC503 re-raises after ROLLBACK
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute("DELETE FROM notes_fts WHERE rel = ?", (note.rel,))
            self.conn.execute("DELETE FROM tasks WHERE rel = ?", (note.rel,))
            self.conn.execute("DELETE FROM problems WHERE rel = ?", (note.rel,))
            self.conn.execute(
                "INSERT OR REPLACE INTO notes ("
                "rel, type, title, area, status, due, next_action, "
                "lead_days, priority, updated, mtime, body, digest"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    note.rel,
                    note.type,
                    note.title,
                    note.area,
                    note.status,
                    note.due.isoformat() if note.due else None,
                    note.next_action,
                    note.lead_days,
                    note.priority,
                    note.updated.isoformat() if note.updated else None,
                    mtime,
                    body,
                    digest,
                ),
            )
            for task in note.tasks:
                self.conn.execute(
                    "INSERT INTO tasks (rel, line, text, done) VALUES (?, ?, ?, ?)",
                    (note.rel, task.line, task.text, 1 if task.done else 0),
                )
            self.conn.execute(
                "INSERT INTO notes_fts (rel, title, body) VALUES (?, ?, ?)",
                (note.rel, note.title, body),
            )
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def remove(self, rel: str) -> None:
        """Delete a note's row, tasks, FTS row and problem, in one transaction.

        Removing a path that isn't indexed does nothing.

        Args:
            rel: The note's path relative to its class folder.
        """  # noqa: DOC501 DOC503 re-raises after ROLLBACK
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute("DELETE FROM notes_fts WHERE rel = ?", (rel,))
            self.conn.execute("DELETE FROM tasks WHERE rel = ?", (rel,))
            self.conn.execute("DELETE FROM problems WHERE rel = ?", (rel,))
            self.conn.execute("DELETE FROM notes WHERE rel = ?", (rel,))
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    def problem(self, rel: str, message: str) -> None:
        """Record that a note failed to parse, dropping any older indexed copy of it.

        Calls :meth:`remove` first, then inserts or replaces the ``problems`` row. ``message``
        is cut to 300 characters.

        Args:
            rel: The note's path relative to its class folder.
            message: The parse error (a ``NoteError`` message, never the note's text).
        """
        self.remove(rel)
        self.conn.execute(
            "INSERT OR REPLACE INTO problems (rel, message) VALUES (?, ?)",
            (rel, message[:300]),
        )

    def search(self, query: str, limit: int = 20, hidden_areas: Sequence[str] = ()) -> list[Hit]:
        """Full-text search over titles and bodies, best match first.

        The query is never passed to FTS5 as syntax. It is split on whitespace; each term
        keeps only letters, digits, ``-`` and ``_`` (``str.isalnum`` or those two); empty terms
        are dropped; at most :data:`MAX_QUERY_TERMS` are kept. Each term is wrapped in double
        quotes and the terms are joined with spaces (FTS5 then requires all of them). No terms
        left means ``[]``. ``limit`` is clamped to 1 .. :data:`MAX_RESULTS`. Results come from
        ``notes_fts MATCH ?`` ordered by ``rank``, with ``snippet(notes_fts, 2, '[', ']', '…',
        12)`` as the snippet and the title from ``notes_fts``.

        Args:
            query: What the Owner or a job typed.
            limit: Most results wanted.
            hidden_areas: Areas whose notes are left out before the limit is applied; a hit
                without a row in ``notes`` is then left out too, and a note without an area stays.

        Returns:
            The hits.
        """
        # Split on whitespace, keep only alnum/-/_ chars, drop empty, keep first 8
        terms: list[str] = []
        for token in query.split():
            cleaned = "".join(c for c in token if c.isalnum() or c in "-_")
            if cleaned:
                terms.append(cleaned)
        terms = terms[:MAX_QUERY_TERMS]
        if not terms:
            return []

        # Wrap each term in double quotes and join with spaces
        fts_query = " ".join(f'"{t}"' for t in terms)

        # Clamp limit to 1..MAX_RESULTS
        clamped_limit = max(1, min(limit, MAX_RESULTS))

        # The areas are filtered in the query: after LIMIT, hidden hits would push out allowed ones
        visible = ""
        if hidden_areas:
            marks = ", ".join("?" for _ in hidden_areas)
            visible = (
                f"AND rel IN (SELECT rel FROM notes WHERE area IS NULL OR area NOT IN ({marks})) "
            )
        rows = self.conn.execute(
            "SELECT rel, title, snippet(notes_fts, 2, '[', ']', '…', 12) "
            f"FROM notes_fts WHERE notes_fts MATCH ? {visible}"
            "ORDER BY rank LIMIT ?",
            (fts_query, *hidden_areas, clamped_limit),
        ).fetchall()

        return [Hit(rel=row[0], title=row[1], snippet=row[2]) for row in rows]
