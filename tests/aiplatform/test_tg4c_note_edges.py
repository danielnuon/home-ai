"""Tests: which saved notes reach a chat's prompt (spec v2 §22.5)."""

from pathlib import Path

from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin
from tests.aiplatform.test_tg4b_note_in_loop import NOW, say


def keep(engine: StandInEngine, text: str, pinned: bool) -> None:
    """Save one note as the Owner."""
    store = engine.memory.memory
    store.save(
        text, scope="owner", kind="fact", source="owner_said", principal="owner", actor="owner"
    )
    store.conn.execute("UPDATE memories SET pinned = ? WHERE text = ?", (int(pinned), text))


def test_pinned_note_appears_in_prompt() -> None:
    """A pinned note "Likes window seats" is in the prompt's note for the message "hello"."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    keep(engine, "Likes window seats", pinned=True)
    prompt, _ = say(engine, "hello")
    assert "window seats" in prompt.note


def test_unpinned_note_requires_matching_question() -> None:
    """An unpinned "The dentist is Dr. Made-up" is there for "When is my dentist visit?" and not for "hello"."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    keep(engine, "The dentist is Dr. Made-up", pinned=False)
    prompt1, _ = say(engine, "hello")
    assert "dentist" not in prompt1.note
    prompt2, _ = say(engine, "When is my dentist visit?")
    assert "dentist" in prompt2.note


def test_notes_do_not_leak_into_turns() -> None:
    """After the reply, no turn of engine.store.turns(thread) holds "window seats" or "From Brain"."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    keep(engine, "Likes window seats", pinned=True)
    prompt, thread = say(engine, "hello")
    assert "window seats" in prompt.note
    for turn in engine.store.turns(thread):
        assert "window seats" not in turn.text
        assert "From Brain" not in turn.text


def test_temporary_chat_excludes_notes() -> None:
    """say(engine, "hello", temporary=True): the note has "2031" and not "window seats"."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    keep(engine, "Likes window seats", pinned=True)
    prompt, _ = say(engine, "hello", temporary=True)
    assert "2031" in prompt.note
    assert "window seats" not in prompt.note


def test_paused_memory_excludes_notes(tmp_path: Path) -> None:
    """With memory_paused_flag set, the note has "2031" and not "window seats"."""
    paused_flag = tmp_path / "paused"
    paused_flag.touch()
    engine = build_standin(StandInOptions(clock=lambda: NOW, memory_paused_flag=paused_flag))
    keep(engine, "Likes window seats", pinned=True)
    prompt, _ = say(engine, "hello")
    assert "2031" in prompt.note
    assert "window seats" not in prompt.note
