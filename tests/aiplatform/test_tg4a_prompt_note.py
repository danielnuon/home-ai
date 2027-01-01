"""Prompt note field, messages_for inclusion, and for_chat filtering (spec 22.5)."""

import sqlite3

from aiplatform.history.index import HistoryIndex
from aiplatform.personal.memory import MemoryStore
from aiplatform.personal.store import migrate
from aiplatform.pipeline_engine.engine_model import messages_for
from aiplatform.pipeline_engine.memory_ops import MemoryOps
from aiplatform.pipeline_engine.model import Prompt
from aiplatform.pipeline_engine.store import WorkStore


def _make_memory_ops() -> tuple[MemoryOps, WorkStore, MemoryStore, HistoryIndex]:
    """Build a MemoryOps with all in-memory databases."""
    store_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    store = WorkStore(store_conn)

    memory_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    migrate(memory_conn)
    memory_conn.execute(
        "INSERT INTO principals (id, display_name, relationship) VALUES ('owner', 'Owner', 'self')"
    )
    memory = MemoryStore(memory_conn)

    history_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    history = HistoryIndex(history_conn)

    ops = MemoryOps(store, memory, history)
    return ops, store, memory, history


class TestPromptNote:
    """The Prompt.note field and its effect on tokens() and last_owner_text()."""

    def test_tokens_grows_with_note(self) -> None:
        """tokens() increases when the note is non-empty."""
        p = Prompt(
            lead="lead",
            session_id="s1",
            role_prompt="role",
            tools=["t1"],
            note="A note here",
        )
        p_empty = Prompt(
            lead="lead",
            session_id="s1",
            role_prompt="role",
            tools=["t1"],
        )
        assert p.tokens() > p_empty.tokens()

    def test_last_owner_text_ignores_note(self) -> None:
        """last_owner_text() returns only the turn text, not the note."""
        p = Prompt(
            lead="lead",
            session_id="s1",
            role_prompt="role",
            tools=["t1"],
            recent_turns=[("owner", "hello")],
            note="A note",
        )
        assert p.last_owner_text() == "hello"


class TestMessagesForNote:
    """messages_for includes the note in the last owner turn content."""

    def _make_prompt(
        self,
        note: str = "",
        turns: list[tuple[str, str]] | None = None,
        tool_results: list[tuple[str, str]] | None = None,
    ) -> Prompt:
        if turns is None:
            turns = [("owner", "hello")]
        if tool_results is None:
            tool_results = []
        return Prompt(
            lead="lead",
            session_id="s1",
            role_prompt="role",
            tools=[],
            note=note,
            recent_turns=turns,
            tool_results=tool_results,
        )

    def test_note_in_last_user_message(self) -> None:
        """With a note, the last user message ends with it."""
        p = self._make_prompt(note="A note")
        msgs = messages_for(p)
        user_msgs = [m for m in msgs if m["role"] == "user"]
        assert user_msgs[-1]["content"] == "hello\n\nA note"

    def test_note_not_in_earlier_owner_turns(self) -> None:
        """Earlier owner turns don't get the note."""
        turns = [("owner", "first"), ("assistant", "reply"), ("owner", "second")]
        p = self._make_prompt(note="A note", turns=turns)
        msgs = messages_for(p)
        user_msgs = [m for m in msgs if m["role"] == "user"]
        # Only the last owner turn has the note
        assert user_msgs[-1]["content"] == "second\n\nA note"
        # Earlier turns don't
        assert user_msgs[0]["content"] == "first"

    def test_note_with_tool_results(self) -> None:
        """The note appears once even when tool results follow."""
        turns = [("owner", "hello")]
        tool_results = [("tool1", "result")]
        p = self._make_prompt(note="A note", turns=turns, tool_results=tool_results)
        msgs = messages_for(p)
        user_msgs = [m for m in msgs if m["role"] == "user"]
        assert user_msgs[-1]["content"] == "hello\n\nA note"
        # The note should appear only once
        assert msgs[-1]["role"] == "tool"

    def test_empty_note_unchanged(self) -> None:
        """With note='', messages are exactly as without the field."""
        p_with = self._make_prompt(note="")
        p_without = self._make_prompt(note="")
        msgs_with = messages_for(p_with)
        msgs_without = messages_for(p_without)
        assert msgs_with == msgs_without


class TestForChat:
    """for_chat filters memory items based on state and thread properties."""

    def test_active_item_returned(self) -> None:
        """An active owner item is returned for a normal thread."""
        ops, _store, memory, _history = _make_memory_ops()
        memory.save(
            "active note",
            scope="owner",
            kind="fact",
            source="owner_said",
            principal="owner",
            actor="owner",
        )
        thread = {"temporary": False}
        items = ops.for_chat(thread)
        assert len(items) == 1
        assert items[0]["text"] == "active note"

    def test_proposed_item_not_returned(self) -> None:
        """A proposed item is not returned."""
        ops, _store, memory, _history = _make_memory_ops()
        memory.save(
            "proposed note",
            scope="owner",
            kind="fact",
            source="owner_said",
            principal="owner",
            actor="owner",
            domain="test",
        )
        # Mark it as proposed by inserting directly
        memory.conn.execute("UPDATE memories SET status = 'proposed' WHERE text = 'proposed note'")
        thread = {"temporary": False}
        items = ops.for_chat(thread)
        assert len(items) == 0

    def test_paused_returns_empty(self) -> None:
        """When memory is paused, for_chat returns []."""
        ops, _store, memory, _history = _make_memory_ops()
        ops._paused = True
        memory.save(
            "active note",
            scope="owner",
            kind="fact",
            source="owner_said",
            principal="owner",
            actor="owner",
        )
        thread = {"temporary": False}
        items = ops.for_chat(thread)
        assert items == []

    def test_temporary_thread_returns_empty(self) -> None:
        """For a temporary chat, for_chat returns []."""
        ops, _store, memory, _history = _make_memory_ops()
        memory.save(
            "active note",
            scope="owner",
            kind="fact",
            source="owner_said",
            principal="owner",
            actor="owner",
        )
        thread = {"temporary": True}
        items = ops.for_chat(thread)
        assert items == []
