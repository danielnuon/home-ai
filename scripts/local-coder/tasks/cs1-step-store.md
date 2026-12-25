---
id: cs1-step-store
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/pipeline_engine/store.py
  - tests/aiplatform/test_cs1_step_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_cs1_step_store.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/store.py tests/aiplatform/test_cs1_step_store.py
  - ruff format --check src/aiplatform/pipeline_engine/store.py tests/aiplatform/test_cs1_step_store.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/store.py
  - pydoclint src/aiplatform/pipeline_engine/store.py
---
# Chat: a reply's tool calls stay out of the message tree

## Goal
In src/aiplatform/pipeline_engine/store.py, class `WorkStore`:
1. `leaf`: skip children whose author is "tool". Today a tool turn has the Owner's message as its parent and is newer than the reply, so showing another branch (`chat.switch`) lands on the tool turn and the reply disappears. Say in the docstring that tool turns are never the leaf.
2. Add `def steps(self, reply_id: str) -> list[Turn]` right after `path`: the turns with `parent_id = ? AND author = 'tool'`, `ORDER BY time, rowid`. Docstring: "The tool calls made while writing the reply ``reply_id``, in order."

## Tests
Create tests/aiplatform/test_cs1_step_store.py. Build the store as `WorkStore(sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False))`, open a thread with `open_thread("atlas", "Test")`, a session with `lead_session(thread_id, "full", "web")`, and add turns with `add_turn(session, parent_id, author, text, tool=...)`.
- Owner turn, then its lead reply, then a tool turn whose parent is the Owner turn: `leaf(thread, owner.id)` is the reply. (Fails before the change.)
- The same with the tool turn's parent being the reply: `leaf` of the owner turn and of the reply are both the reply.
- Two replies to one Owner turn, the second newer: `leaf` is the second; `leaf` of the first is the first.
- A following Owner turn under the reply, with tool turns under the reply added later: `leaf` is the following Owner turn.
- `steps(reply)` gives only the tool turns under that reply, oldest first; another reply's are not in it; a reply without any gives [].
- Through the engine: in the style of `test_edit_and_regenerate_add_branches_beside_the_original` in tests/aiplatform/test_front_door.py (import `UID, chat, engine, turns, wait_idle` from `tests.aiplatform.test_front_door`), ask "What is the status of work?", edit that message to "Hello", then `chat.switch` to the first Owner message: the messages shown are the first question and its reply.

## Read only these
- `sed -n '/    def path/,/    # Summaries/p' src/aiplatform/pipeline_engine/store.py`
- `sed -n '/^UID/,/^def discord/p' tests/aiplatform/test_front_door.py`
- `sed -n '/^def test_edit_and_regenerate/,$p' tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
