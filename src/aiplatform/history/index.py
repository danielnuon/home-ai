"""The conversation history index: keyword search over past threads (spec 15.9.4; decision 231).

``history.db`` (internal threads; 3.x table: ``/var/lib/aiplatform/index/history/``) holds one
FTS5 row per Owner message, lead reply and closing summary of every non-temporary thread, and a
plain ``threads`` table with what a result shows. This is the keyword half of the hybrid
retrieval of 15.9.4; local embeddings join it once the EMBED family is wired. Restricted threads
are never indexed here: their index, ``history-restricted.db``, arrives with Phase 10.

The Owner's or a lead's words never reach FTS5's query language: ``fts_query`` turns them into
quoted terms, so a query cannot use ``NEAR``, column filters or other operators.
"""

import sqlite3
from dataclasses import dataclass
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, lead TEXT NOT NULL, state TEXT NOT NULL,
  created TEXT NOT NULL, last_activity TEXT NOT NULL, closing_summary TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS entries USING fts5(
  text, thread_id UNINDEXED, turn_id UNINDEXED, author UNINDEXED,
  tokenize = 'unicode61 remove_diacritics 2'
);
"""

INDEXED_AUTHORS = ("owner", "lead")
"""Turn authors that are indexed; tool turns never are (15.9.4)."""

LIMIT = 10
EXCERPTS = 3
EXCERPT_TOKENS = 12
"""Words of context ``snippet`` keeps around a match."""

MAX_TERMS = 12
"""Words of a query used; the rest are dropped."""


@dataclass(frozen=True)
class Excerpt:
    """One matching message: its turn id (``"summary"`` for the closing summary) and text."""

    turn_id: str
    text: str


@dataclass(frozen=True)
class Hit:
    """One matching thread, as ``history.search`` returns it."""

    thread_id: str
    title: str
    lead: str
    state: str
    created: str
    last_activity: str
    closing_summary: str | None
    excerpts: tuple[Excerpt, ...]


def migrate(conn: sqlite3.Connection) -> None:
    """Create the index's tables from ``SCHEMA``."""
    conn.executescript(SCHEMA)


def fts_query(words: str) -> str | None:
    """Turn ``words`` into an FTS5 MATCH expression.

    - Split on whitespace, keep only words with at least one alphanumeric
      character, and keep at most ``MAX_TERMS`` of them.
    - Each kept word is double-quoted (escaping internal ``"`` as ``""``).
    - Returns ``None`` when no terms survive.

    Args:
        words: The query in plain words.

    Returns:
        The expression, or None.
    """
    # A NUL ends FTS5's query string early ("unterminated string"), so control characters go.
    words = "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in words)
    terms = [w for w in words.split() if any(ch.isalnum() for ch in w)][:MAX_TERMS]
    if not terms:
        return None
    return " ".join('"' + term.replace('"', '""') + '"' for term in terms)


class HistoryIndex:
    """``history.db``: index threads, drop them, search them."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Use ``conn`` (autocommit) and create the tables if needed."""
        conn.row_factory = sqlite3.Row
        migrate(conn)
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("INSERT INTO entries(entries, rank) VALUES('secure-delete', 1)")
        self.conn = conn

    def index_thread(self, thread: dict[str, Any], turns: list[dict[str, Any]]) -> int:
        """Replace everything indexed for ``thread`` with its current turns; return rows indexed.

        ``thread`` is a ``tasks.db`` thread row as a dict (``id``, ``title``, ``lead``,
        ``state``, ``created``, ``last_activity``, ``temporary``, ``data_class``, ``outcome``,
        ``summary``); ``turns`` are dicts with ``id``, ``author`` and ``text``.

        - A thread with ``temporary`` true or ``data_class == "restricted"`` is removed from the
          index (as ``remove``) and 0 is returned.
        - Otherwise, in one transaction: delete the thread's ``entries`` rows, upsert its
          ``threads`` row (``title`` falls back to the id when empty or None; ``closing_summary``
          is ``thread.get("summary")``), and insert one ``entries`` row per turn whose ``author``
          is in ``INDEXED_AUTHORS`` and whose ``text.strip()`` is not empty, plus one row with
          ``turn_id = "summary"`` and ``author = "lead"`` for a non-empty closing summary.

        Args:
            thread: The thread row.
            turns: Its turns, in any order.

        Returns:
            How many ``entries`` rows the thread now has.

        Raises:
            Exception: Whatever SQLite raised, after rolling the change back.
        """
        if thread.get("temporary") or thread.get("data_class") == "restricted":
            self.remove(thread["id"])
            return 0

        tid = thread["id"]
        title = thread.get("title") or tid
        closing_summary = thread.get("summary")

        self.conn.execute("BEGIN")
        try:
            # Delete old entries for this thread
            self.conn.execute("DELETE FROM entries WHERE thread_id = ?", (tid,))

            # Upsert the threads row
            self.conn.execute(
                "INSERT INTO threads "
                "(id, title, lead, state, created, last_activity, closing_summary) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "title = excluded.title, "
                "lead = excluded.lead, "
                "state = excluded.state, "
                "created = excluded.created, "
                "last_activity = excluded.last_activity, "
                "closing_summary = excluded.closing_summary",
                (
                    tid,
                    title,
                    thread["lead"],
                    thread["state"],
                    thread["created"],
                    thread["last_activity"],
                    closing_summary,
                ),
            )

            # Insert indexed turns
            count = 0
            for turn in turns:
                if turn["author"] in INDEXED_AUTHORS and turn["text"].strip():
                    self.conn.execute(
                        "INSERT INTO entries "
                        "(text, thread_id, turn_id, author) "
                        "VALUES (?, ?, ?, ?)",
                        (turn["text"], tid, turn["id"], turn["author"]),
                    )
                    count += 1

            # Insert summary row if non-empty
            if closing_summary:
                self.conn.execute(
                    "INSERT INTO entries (text, thread_id, turn_id, author) VALUES (?, ?, ?, ?)",
                    (closing_summary, tid, "summary", "lead"),
                )
                count += 1

            self.conn.execute("COMMIT")
            return count
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def remove(self, thread_id: str) -> None:
        """Drop a thread and its entries (forgotten, purged or made temporary, 15.9.4).

        Args:
            thread_id: The thread; an unknown id changes nothing.

        Raises:
            Exception: Whatever SQLite raised, after rolling the change back.
        """
        self.conn.execute("BEGIN")
        try:
            self.conn.execute("DELETE FROM entries WHERE thread_id = ?", (thread_id,))
            self.conn.execute("DELETE FROM threads WHERE id = ?", (thread_id,))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def search(
        self,
        words: str,
        *,
        lead: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = LIMIT,
    ) -> list[Hit]:
        """Return up to ``limit`` threads matching every word, best first.

        - ``fts_query(words)`` None gives ``[]``. ``limit`` is clamped to 1..``LIMIT``.
        - Match with ``entries MATCH ?``; rank threads by their best (lowest) ``bm25(entries)``,
          ties broken by newer ``last_activity``, then ``thread_id``.
        - ``lead`` keeps only that lead's threads; ``since`` and ``until`` (ISO date or
          date-time) keep threads whose ``last_activity[:10]`` is ``>= since[:10]`` and
          ``<= until[:10]``. Filters apply before ``limit``.
        - Each hit carries at most ``EXCERPTS`` excerpts, best first, each
          ``snippet(entries, 0, '[', ']', '…', EXCERPT_TOKENS)``.

        Args:
            words: The query in plain words.
            lead: Only this lead's threads.
            since: Earliest last-activity date.
            until: Latest last-activity date.
            limit: Most threads returned.

        Returns:
            The hits.
        """
        query = fts_query(words)
        if query is None:
            return []
        limit = max(1, min(limit, LIMIT))
        best: dict[str, float] = {}
        for row in self.conn.execute(
            "SELECT thread_id, rank FROM entries WHERE entries MATCH ?", (query,)
        ):
            tid = row["thread_id"]
            best[tid] = min(best.get(tid, row["rank"]), row["rank"])
        threads = []
        for tid, score in best.items():
            t = self.conn.execute("SELECT * FROM threads WHERE id = ?", (tid,)).fetchone()
            day = t["last_activity"][:10]
            if lead is not None and t["lead"] != lead:
                continue
            if since is not None and day < since[:10]:
                continue
            if until is not None and day > until[:10]:
                continue
            threads.append((score, t))
        # Best score first; ties: newer last_activity first, then id.
        threads.sort(key=lambda pair: pair[1]["id"])
        threads.sort(key=lambda pair: pair[1]["last_activity"], reverse=True)
        threads.sort(key=lambda pair: pair[0])
        hits = []
        for _score, t in threads[:limit]:
            excerpts = self.conn.execute(
                "SELECT turn_id, snippet(entries, 0, '[', ']', '…', ?) AS text FROM entries"
                " WHERE entries MATCH ? AND thread_id = ? ORDER BY rank LIMIT ?",
                (EXCERPT_TOKENS, query, t["id"], EXCERPTS),
            ).fetchall()
            hits.append(
                Hit(
                    t["id"],
                    t["title"],
                    t["lead"],
                    t["state"],
                    t["created"],
                    t["last_activity"],
                    t["closing_summary"],
                    tuple(Excerpt(e["turn_id"], e["text"]) for e in excerpts),
                )
            )
        return hits
