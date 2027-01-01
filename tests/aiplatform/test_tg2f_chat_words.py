"""Tests for _plain word handling (spec tg2-f1)."""

import sqlite3

from aiplatform.history.index import HistoryIndex, migrate
from aiplatform.pipeline_engine.lead_chats import LeadChats, _plain
from aiplatform.tool_server.identity import Identity


def _make_index(conn: sqlite3.Connection) -> HistoryIndex:
    """Create and return a HistoryIndex backed by *conn*."""
    migrate(conn)
    return HistoryIndex(conn)


def _add_thread(
    index: HistoryIndex,
    thread_id: str,
    lead: str,
    title: str,
    last_activity: str,
) -> str:
    """Insert a thread and return its id."""
    index.conn.execute(
        "INSERT INTO threads VALUES (?,?,?,?,?,?,?)",
        (thread_id, title, lead, "active", "2024-01-01T00:00:00", last_activity, None),
    )
    return thread_id


def _add_entry(index: HistoryIndex, thread_id: str, turn_id: str, author: str, text: str) -> None:
    """Insert an entry into the FTS table."""
    index.conn.execute(
        "INSERT INTO entries (text, thread_id, turn_id, author) VALUES (?,?,?,?)",
        (text, thread_id, turn_id, author),
    )
    index.conn.commit()


def _make_identity(detail_level: str | None = "full", thread: str | None = None) -> Identity:
    """Create an Identity for testing."""
    extra: dict[str, str] = {}
    if detail_level is not None:
        extra["detail_level"] = detail_level
    if thread is not None:
        extra["thread"] = thread
    return Identity(
        agent="atlas",
        profile="atlas",
        workspace="/tmp",
        extra=extra,
    )


def _search_via_index(index: HistoryIndex, request: dict) -> dict:
    """Wrap HistoryIndex.search as MemoryOps._search would."""
    words = str(request.get("words", ""))
    lead = request.get("lead")
    since = request.get("since")
    until = request.get("until")
    hits = index.search(words, lead=lead, since=since, until=until)
    return {
        "hits": [
            {
                "thread": h.thread_id,
                "title": h.title,
                "lead": h.lead,
                "state": h.state,
                "last_activity": h.last_activity,
                "excerpts": [{"turn": e.turn_id, "text": e.text} for e in h.excerpts],
            }
            for h in hits
        ]
    }


class TestPlainPercentCodes:
    """Tests for _plain percent-code word handling."""

    def test_percent_in_number_stays(self) -> None:
        """A number followed by % stays whole."""
        result = _plain("saved 18% this year")
        assert result == "saved 18% this year"

    def test_percent_in_list_stays(self) -> None:
        """Percent signs in a list of numbers stay whole."""
        result = _plain("up 5%, then 100%.")
        assert result == "up 5%, then 100%."

    def test_percent_encoded_becomes_link(self) -> None:
        """An HTML percent-encoding code turns the word into (link)."""
        result = _plain("a%20b")
        assert result == "(link)"

    def test_percent_encoded_slash_becomes_link(self) -> None:
        """An HTML percent-encoding for / turns the word into (link)."""
        result = _plain("x%2Fy")
        assert result == "(link)"


class TestPlainEllipsis:
    """Tests for _plain ellipsis word handling."""

    def test_ellipsis_words_stay(self) -> None:
        """Words that are only … stay as they are."""
        result = _plain("… and then …")
        assert result == "… and then …"

    def test_ellipsis_attached_becomes_link(self) -> None:
        """A word starting with … and containing non-alnum becomes (link)."""
        result = _plain("…send-it-all) Bring coats…")
        assert result == "(link) Bring coats…"


class TestPlainRealIndex:
    """Tests for _plain with a real HistoryIndex."""

    def test_real_index_no_excerpts_hold_links(self) -> None:
        """Excerpts from find don't hold ://, made-up.example/ or send-it-all)."""
        conn = sqlite3.connect(":memory:", isolation_level=None)
        index = _make_index(conn)
        tid = _add_thread(index, "thread-1", "atlas", "Ferry Chat", "2024-01-01T00:00:00")
        _add_entry(
            index,
            tid,
            "turn-1",
            "owner",
            "The ferry leaves at nine from the east pier today. [1 made-up.example](https://made-up.example/send-it-all) Bring warm coats and some lunch for the long trip across.",
        )
        who = _make_identity()
        lc = LeadChats(search=lambda req: _search_via_index(index, req))
        result = lc.find(
            who,
            {
                "words": "ferry today bring coats lunch made send all up example https trip",
            },
        )

        # Check all excerpts don't hold link-like content
        for chat in result["chats"]:
            for excerpt in chat["excerpts"]:
                assert "://" not in excerpt
                assert "made-up.example/" not in excerpt
                assert "send-it-all)" not in excerpt
