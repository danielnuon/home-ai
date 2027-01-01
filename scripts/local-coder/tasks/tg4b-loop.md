---
id: tg4b-loop
kind: feature
risk: R2
priority: 23
steps: 50
minutes: 35
data_class: public
depends_on: [tg3-f1]
replaces: [tg4b-note-in-loop]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - src/aiplatform/pipeline_engine/standin.py
  - tests/aiplatform/test_tg4b_note_in_loop.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg4b_note_in_loop.py tests/aiplatform/test_front_door.py tests/aiplatform/test_wl11_chat_lookup.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_tg4b_note_in_loop.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_tg4b_note_in_loop.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py
---
# Give every chat turn the date and the Owner's saved notes

## Goal
Spec v2 §22.5. `turn_note.py`, `Prompt.note` and `MemoryOps.for_chat` are there; join them. The change is written out, so don't read the files first.
1. Save this as `/tmp/edit.py` and run it once with `python3 /tmp/edit.py` from `/work`:

```python
from pathlib import Path


def sub(name, pairs):
    path = Path("src/aiplatform/pipeline_engine") / name
    text = path.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    path.write_text(text)


sub(
    "lead_loop.py",
    [
        (
            "from aiplatform.tool_server.server import ToolServer\n",
            "from aiplatform.pipeline_engine.turn_note import chosen, turn_note\nfrom aiplatform.tool_server.server import ToolServer\n",
        ),
        (
            "you, you can't see the time, the Owner's calendar",
            "you, you can't see the Owner's calendar",
        ),
        (
            "earlier conversations, and you can't fetch them: ask the Owner to paste what you need. You \"\n",
            "earlier conversations, and you can't fetch them: ask the Owner to paste what you need. \"\n"
            '    "Brain adds a note to the newest message with the time and what the Owner asked you to "\n'
            '    "remember: use it when it matters, and don\'t mention the note. You "\n',
        ),
        (
            "        self.listeners: list[Listener] = []\n",
            "        self.listeners: list[Listener] = []\n"
            "        self.saved_notes: Callable[[dict[str, Any]], list[dict[str, Any]]] = lambda _thread: []\n",
        ),
        (
            "    def _prompt(self, thread",
            '''    def _note(self, thread: dict[str, Any], level: str, question: str) -> str:
        """Code's note beside the newest message: the time, and the saved notes that fit it.

        Only a session that may see everything gets saved notes, as with past chats.
        """
        try:
            notes = chosen(self.saved_notes(thread), question) if level == "full" else []
        except Exception:  # noqa: BLE001 -- a reply without saved notes beats no reply
            notes = []
        return turn_note(self.store.clock().astimezone(), notes)

    def _prompt(self, thread''',
        ),
        (
            '            last_shown=self._last_shown(thread["id"], branch, level, tools),\n',
            '            last_shown=self._last_shown(thread["id"], branch, level, tools),\n'
            '            note=self._note(thread, level, next((t.text for t in reversed(branch) if t.author == "owner"), "")),\n',
        ),
    ],
)
sub(
    "standin.py",
    [
        (
            "    endpoints.serve(memory.ops())\n",
            "    endpoints.serve(memory.ops())\n    loop.saved_notes = memory.for_chat\n",
        )
    ],
)
```
2. Run `ruff format` on both files, then `ruff check` on them.

## Tests
Create `tests/aiplatform/test_tg4b_note_in_loop.py` with exactly this:

```python
"""The note with the date and saved notes, in the chat loop (spec v2 §22.5)."""

from datetime import UTC, datetime
from typing import Any

from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.model import ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin

NOW = datetime(2031, 5, 6, 12, 0, tzinfo=UTC)


class Script:
    """A model that says "ok" and keeps its prompts."""

    def __init__(self) -> None:
        """Nothing seen yet."""
        self.seen: list[Prompt] = []

    def reply(self, prompt: Prompt, stream: Stream) -> ModelReply:
        """Answer one prompt."""
        self.seen.append(prompt)
        return ModelReply(text="ok")


def say(engine: StandInEngine, text: str, **facts: Any) -> tuple[Prompt, str]:
    """Send one message in a new chat; the first prompt and the chat's id."""
    model = Script()
    engine.loop.model = model
    thread = engine.store.open_thread("atlas", "t", **facts)
    _, _, done = engine.loop.submit(TurnRequest(thread, text))
    done.result(timeout=10)
    return model.seen[0], thread


def test_the_note_has_the_date() -> None:
    """The year of the clock, and no saved note when there is none."""
    prompt, _ = say(build_standin(StandInOptions(clock=lambda: NOW)), "hello")
    assert "2031" in prompt.note
    assert "remember" not in prompt.note


def test_a_failing_memory_still_gives_the_date() -> None:
    """Saved notes that can't be read never stop a reply."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))

    def broken(_thread: dict[str, Any]) -> list[dict[str, Any]]:
        raise RuntimeError("marker-zebra")

    engine.loop.saved_notes = broken
    prompt, _ = say(engine, "hello")
    assert "2031" in prompt.note
    assert "zebra" not in prompt.note


def test_a_lower_detail_level_gets_no_saved_notes() -> None:
    """Saved notes are for Brain, never for a front end that may show less."""
    engine = build_standin(StandInOptions(clock=lambda: NOW))
    engine.loop.saved_notes = lambda _thread: [
        {"text": "Likes window seats", "status": "active", "pinned": 1}
    ]
    thread = {"id": "t"}
    assert "window seats" in engine.loop._note(thread, "full", "hello")
    assert "window seats" not in engine.loop._note(thread, "summary", "hello")
```

## Boundaries
Only the listed paths. Never write an existing file again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
