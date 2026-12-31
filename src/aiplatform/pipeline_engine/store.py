"""Threads, lead sessions and transcripts in ``tasks.db`` (spec 15.8, 23.1).

The engine is the only writer. Every session state change is recorded with its cause, and the
thread's state is derived again from its sessions after each one, in the order of 15.8.3, so no
agent ever sets a thread's state (15.8.10). Turns form a tree per thread: an edit or a regenerated
reply is a sibling, and ``head_turn`` marks the branch on show (15.9.8).
"""

import secrets
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from aiplatform.task_store.store import migrate

LIVE_STATES = ("queued", "running", "waiting", "idle")
"""Lead session states that hold a context in the pool (15.8.2, live-session cap)."""


@dataclass(frozen=True)
class Turn:
    """One message in a thread's transcript: the Owner's, the lead's or a tool result."""

    id: str
    thread_id: str
    session_id: str | None
    parent_id: str | None
    author: str
    front_end: str
    detail_level: str
    text: str
    tool: str | None
    state: str
    time: str


def _new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(3).upper()}"


def derive_state(thread: dict[str, Any], sessions: list[dict[str, Any]]) -> str:
    """A thread's state from its sessions, first rule wins (15.8.3, the rules Phase 5 has)."""
    open_states = [s["state"] for s in sessions if s["state"] != "ended"]
    rules = (
        ("resolved", bool(thread["resolved_at"])),
        ("blocked", "blocked" in open_states),
        (
            "needs_owner",
            any(s["state"] == "waiting" and s["waiting_on"] == "owner" for s in sessions),
        ),
        ("paused", bool(open_states) and all(state == "paused" for state in open_states)),
        ("working", any(state in ("queued", "running") for state in open_states)),
        ("waiting", "waiting" in open_states),
    )
    return next((state for state, applies in rules if applies), "idle")


class WorkStore:
    """The engine's view of ``tasks.db``; safe to share between the loop's threads."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], datetime] | None = None):
        """Migrate ``conn`` and keep it; ``clock`` gives the time (UTC now by default)."""
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        self.conn = conn
        self.clock = clock or (lambda: datetime.now(UTC))
        self.lock = threading.RLock()

    def now(self) -> str:
        """The current time as stored."""
        return self.clock().isoformat()

    def _rows(self, sql: str, *args: object) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(row) for row in self.conn.execute(sql, args)]

    def _one(self, sql: str, *args: object) -> dict[str, Any] | None:
        rows = self._rows(sql, *args)
        return rows[0] if rows else None

    def _write(self, sql: str, *args: object) -> None:
        with self.lock:
            self.conn.execute(sql, args)

    # Threads

    def open_thread(self, lead: str, title: str, **facts: Any) -> str:
        """Open a thread with ``lead``; ``facts`` may set kind, data_class, temporary, learn."""
        thread_id = _new_id("TH")
        now = self.now()
        self._write(
            "INSERT INTO threads (id, kind, lead, data_class, principal, created, last_activity,"
            " opened_via, title, temporary, learn, parent_thread) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            thread_id,
            facts.get("kind", "conversation"),
            lead,
            facts.get("data_class", "internal"),
            facts.get("principal", "owner"),
            now,
            now,
            facts.get("opened_via", "web_chat"),
            title,
            int(facts.get("temporary", False)),
            int(facts.get("learn", not facts.get("temporary", False))),
            facts.get("parent_thread"),
        )
        return thread_id

    def thread(self, thread_id: str) -> dict[str, Any] | None:
        """One thread's row."""
        return self._one("SELECT * FROM threads WHERE id = ?", thread_id)

    def threads(self, lead: str | None = None) -> list[dict[str, Any]]:
        """Threads, newest activity first, optionally one lead's."""
        if lead is None:
            return self._rows("SELECT * FROM threads ORDER BY last_activity DESC")
        return self._rows("SELECT * FROM threads WHERE lead = ? ORDER BY last_activity DESC", lead)

    def set_thread(self, thread_id: str, **fields: Any) -> None:
        """Change a thread's title, head turn, flags or Discord thread."""
        allowed = {"title", "head_turn", "temporary", "learn", "discord_thread_id"}
        for name, value in fields.items():
            if name not in allowed:
                raise ValueError(f"{name} is not set this way")
            self._write(f"UPDATE threads SET {name} = ? WHERE id = ?", value, thread_id)

    def resolve(self, thread_id: str, outcome: str, actor: str) -> None:
        """Resolve a thread and end its lead sessions with ``thread_resolved`` (15.8.7)."""
        now = self.now()
        with self.lock:
            for session in self.sessions(thread_id):
                if session["state"] != "ended":
                    self.set_session(session["id"], "ended", cause="resolved", actor=actor)
            self._write(
                "UPDATE threads SET resolved_at = ?, outcome = ? WHERE id = ?",
                now,
                outcome,
                thread_id,
            )
            self.rederive(thread_id, None, "resolved", actor)

    def reopen(self, thread_id: str, actor: str) -> None:
        """Reopen a resolved or archived thread; its next message starts a new lead session."""
        with self.lock:
            thread = self.thread(thread_id)
            if thread is None:
                raise KeyError(thread_id)
            # The state changes with resolved_at in one write (the table's CHECK ties them).
            state = derive_state(thread | {"resolved_at": None}, self.sessions(thread_id))
            self._write(
                "UPDATE threads SET resolved_at = NULL, archived_at = NULL, outcome = NULL,"
                " state = ?, last_activity = ? WHERE id = ?",
                state,
                self.now(),
                thread_id,
            )
            self._write(
                "INSERT INTO thread_events (thread_id, session_id, from_state, to_state,"
                " cause, actor, time) VALUES (?,?,?,?,?,?,?)",
                thread_id,
                None,
                thread["state"],
                state,
                "reopened",
                actor,
                self.now(),
            )

    def move(self, thread_id: str, lead: str, actor: str) -> None:
        """Give a thread to another lead: its lead sessions end, the new lead starts afresh."""
        with self.lock:
            for session in self.sessions(thread_id):
                if session["state"] != "ended":
                    self.set_session(session["id"], "ended", cause="moved", actor=actor)
            self._write("UPDATE threads SET lead = ? WHERE id = ?", lead, thread_id)
            self.rederive(thread_id, None, "moved", actor)

    # Sessions

    def sessions(self, thread_id: str) -> list[dict[str, Any]]:
        """A thread's sessions, oldest first."""
        return self._rows("SELECT * FROM sessions WHERE thread_id = ? ORDER BY started", thread_id)

    def session(self, session_id: str) -> dict[str, Any] | None:
        """One session's row."""
        return self._one("SELECT * FROM sessions WHERE id = ?", session_id)

    def lead_session(self, thread_id: str, level: str, front_end: str) -> dict[str, Any]:
        """The thread's open lead session at ``level``, started ``idle`` if there is none."""
        with self.lock:
            found = self._one(
                "SELECT * FROM sessions WHERE thread_id = ? AND kind = 'lead' AND state <> 'ended'"
                " AND detail_level = ?",
                thread_id,
                level,
            )
            if found is not None:
                if found["front_end"] != front_end and found["front_end"] != "both":
                    self._write("UPDATE sessions SET front_end = 'both' WHERE id = ?", found["id"])
                    found["front_end"] = "both"
                return found
            thread = self.thread(thread_id)
            if thread is None:
                raise KeyError(thread_id)
            session_id = _new_id("S")
            self._write(
                "INSERT INTO sessions (id, thread_id, kind, employee, front_end, detail_level,"
                " state, started, last_event) VALUES (?,?,'lead',?,?,?,'idle',?,?)",
                session_id,
                thread_id,
                thread["lead"],
                front_end,
                level,
                self.now(),
                self.now(),
            )
            return self._one("SELECT * FROM sessions WHERE id = ?", session_id) or {}

    def set_session(self, session_id: str, state: str, *, cause: str, actor: str = "engine",
                    waiting_on: str | None = None) -> None:  # fmt: skip
        """Move a session to ``state`` and derive its thread's state again (15.8.2, 15.8.3)."""
        now = self.now()
        ended = (now, "thread_resolved" if cause == "resolved" else "completed")
        with self.lock:
            self._write(
                "UPDATE sessions SET state = ?, waiting_on = ?, last_event = ?, ended = ?,"
                " end_reason = ? WHERE id = ?",
                state,
                waiting_on if state == "waiting" else None,
                now,
                ended[0] if state == "ended" else None,
                ended[1] if state == "ended" else None,
                session_id,
            )
            session = self.session(session_id)
            if session is not None and session["thread_id"] is not None:
                self.rederive(session["thread_id"], session_id, cause, actor)

    def rederive(self, thread_id: str, session_id: str | None, cause: str, actor: str) -> str:
        """Derive the thread's state, store it, and record the change if there is one."""
        with self.lock:
            thread = self.thread(thread_id)
            if thread is None:
                raise KeyError(thread_id)
            state = derive_state(thread, self.sessions(thread_id))
            if state != thread["state"]:
                self._write(
                    "UPDATE threads SET state = ?, last_activity = ? WHERE id = ?",
                    state,
                    self.now(),
                    thread_id,
                )
                self._write(
                    "INSERT INTO thread_events (thread_id, session_id, from_state, to_state,"
                    " cause, actor, time) VALUES (?,?,?,?,?,?,?)",
                    thread_id,
                    session_id,
                    thread["state"],
                    state,
                    cause,
                    actor,
                    self.now(),
                )
            return state

    def live_lead_sessions(self) -> list[dict[str, Any]]:
        """Lead sessions holding a context, least recently active first."""
        marks = ",".join("?" * len(LIVE_STATES))
        return self._rows(
            f"SELECT * FROM sessions WHERE kind = 'lead' AND state IN ({marks})"
            " ORDER BY last_event",
            *LIVE_STATES,
        )

    # Turns

    def add_turn(self, session: dict[str, Any], parent_id: str | None, author: str, text: str,
                 **extra: str) -> Turn:  # fmt: skip
        """Append a turn under ``parent_id``; ``extra`` may set front_end, tool and state."""
        turn_id = _new_id("T")
        now = self.now()
        with self.lock:
            self._write(
                "INSERT INTO turns (id, thread_id, session_id, parent_id, author, front_end,"
                " detail_level, text, tool, state, time) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                turn_id,
                session["thread_id"],
                session["id"],
                parent_id,
                author,
                extra.get("front_end", "web"),
                session["detail_level"],
                text,
                extra.get("tool"),
                extra.get("state", "done"),
                now,
            )
            self._write(
                "UPDATE threads SET last_activity = ? WHERE id = ?", now, session["thread_id"]
            )
        turn = self.turn(turn_id)
        if turn is None:
            raise KeyError(turn_id)
        return turn

    def recover(self) -> list[str]:
        """After a restart: replies left mid-stream end as stopped, and busy sessions go idle.

        Returns:
            The ids of the sessions set idle.
        """
        self._write("UPDATE turns SET state = 'stopped' WHERE state = 'streaming'")
        busy = self._rows(
            "SELECT id FROM sessions WHERE kind = 'lead' AND state IN ('running', 'queued')"
        )
        for row in busy:
            self.set_session(row["id"], "idle", cause="restart")
        return [row["id"] for row in busy]

    def update_turn(self, turn_id: str, text: str, state: str) -> None:
        """Replace a streaming turn's text and state."""
        self._write("UPDATE turns SET text = ?, state = ? WHERE id = ?", text, state, turn_id)

    def turn(self, turn_id: str) -> Turn | None:
        """One turn."""
        row = self._one("SELECT * FROM turns WHERE id = ?", turn_id)
        return Turn(**row) if row else None

    def turns(self, thread_id: str) -> list[Turn]:
        """Every turn of a thread, oldest first."""
        rows = self._rows("SELECT * FROM turns WHERE thread_id = ? ORDER BY time, rowid", thread_id)
        return [Turn(**row) for row in rows]

    def path(self, thread_id: str, upto: str | None) -> list[Turn]:
        """The branch from the first turn down to ``upto``, oldest first."""
        by_id = {turn.id: turn for turn in self.turns(thread_id)}
        out: list[Turn] = []
        cursor = by_id.get(upto or "")
        while cursor is not None:
            out.append(cursor)
            cursor = by_id.get(cursor.parent_id or "")
        return out[::-1]

    def steps(self, reply_id: str) -> list[Turn]:
        """The tool calls made while writing the reply ``reply_id``, in order."""
        rows = self._rows(
            "SELECT * FROM turns WHERE parent_id = ? AND author = 'tool' ORDER BY time, rowid",
            reply_id,
        )
        return [Turn(**row) for row in rows]

    def leaf(self, thread_id: str, turn_id: str) -> str:
        """The newest turn on the branch that runs through ``turn_id``, skipping tool turns.

        Tool turns are never the leaf.
        """
        by_id = {turn.id: turn for turn in self.turns(thread_id)}
        current = turn_id
        while True:
            # If current is a tool turn, walk up to its parent first
            current_turn = by_id.get(current)
            if current_turn is not None and current_turn.author == "tool":
                current = current_turn.parent_id or ""
                continue
            children = [t for t in by_id.values() if t.parent_id == current and t.author != "tool"]
            if not children:
                return current
            current = children[-1].id

    # Summaries

    def summary(self, thread_id: str, level: str) -> dict[str, Any] | None:
        """The thread's summary written at ``level``, with the turn it covers up to."""
        return self._one(
            "SELECT * FROM thread_summaries WHERE thread_id = ? AND detail_level = ?",
            thread_id,
            level,
        )

    def save_summary(self, thread_id: str, level: str, text: str, upto: str | None) -> None:
        """Write the thread's summary at ``level``, replacing the last one."""
        self._write(
            "INSERT OR REPLACE INTO thread_summaries (thread_id, detail_level, text, upto_turn,"
            " time) VALUES (?,?,?,?,?)",
            thread_id,
            level,
            text,
            upto,
            self.now(),
        )
