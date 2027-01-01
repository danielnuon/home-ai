---
id: tg4c-note-edges
kind: tests
risk: R2
priority: 23
steps: 50
minutes: 35
data_class: public
depends_on: [tg4b-loop]
replaces: [tg4b-note-in-loop]
allowed_paths:
  - tests/aiplatform/test_tg4c_note_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg4c_note_edges.py tests/aiplatform/test_tg4b_note_in_loop.py
  - ruff check tests/aiplatform/test_tg4c_note_edges.py
  - ruff format --check tests/aiplatform/test_tg4c_note_edges.py
---
# Tests: which saved notes reach a chat's prompt

## Goal
`tests/aiplatform/test_tg4b_note_in_loop.py` has `NOW` and `say(engine, text, **facts)`, which opens a chat, sends one message and returns the first prompt and the chat's id. Import both (`from tests.aiplatform.test_tg4b_note_in_loop import NOW, say`). Write `tests/aiplatform/test_tg4c_note_edges.py`.

Save a note with this helper; `engine.memory` is the `MemoryOps`:

```python
def keep(engine: StandInEngine, text: str, pinned: bool) -> None:
    """Save one note as the Owner."""
    store = engine.memory.memory
    store.save(
        text, scope="owner", kind="fact", source="owner_said", principal="owner", actor="owner"
    )
    store.conn.execute("UPDATE memories SET pinned = ? WHERE text = ?", (int(pinned), text))
```

Tests, each with `build_standin(StandInOptions(clock=lambda: NOW))`:
- A pinned note "Likes window seats" is in the prompt's `note` for the message "hello".
- An unpinned "The dentist is Dr. Made-up" is there for "When is my dentist visit?" and not for "hello".
- After the reply, no turn of `engine.store.turns(thread)` holds "window seats" or "From Brain". So the writer of web searches, which reads stored turns, never gets it.
- `say(engine, "hello", temporary=True)`: the note has "2031" and not "window seats".
- With `StandInOptions(clock=lambda: NOW, memory_paused_flag=tmp_path / "paused")` and that file there (`touch()`) before the engine is built: "2031" and not "window seats".

If a test fails because the product does something else, don't change the test: say so in the last message and stop.

## Read only these
- `sed -n 1,55p tests/aiplatform/test_tg4b_note_in_loop.py`
- `sed -n '/^class MemoryOps/,/^    def _expire/p' src/aiplatform/pipeline_engine/memory_ops.py`

## Boundaries
Only the listed paths. Never write an existing file again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
