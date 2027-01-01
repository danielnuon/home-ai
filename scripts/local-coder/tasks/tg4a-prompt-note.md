---
id: tg4a-prompt-note
kind: feature
risk: R2
priority: 23
steps: 60
minutes: 40
data_class: public
depends_on: [tg3-turn-note]
allowed_paths:
  - src/aiplatform/pipeline_engine/model.py
  - src/aiplatform/pipeline_engine/engine_model.py
  - src/aiplatform/pipeline_engine/memory_ops.py
  - tests/aiplatform/test_tg4a_prompt_note.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg4a_prompt_note.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/model.py src/aiplatform/pipeline_engine/engine_model.py src/aiplatform/pipeline_engine/memory_ops.py tests/aiplatform/test_tg4a_prompt_note.py
  - ruff format --check src/aiplatform/pipeline_engine/model.py src/aiplatform/pipeline_engine/engine_model.py src/aiplatform/pipeline_engine/memory_ops.py tests/aiplatform/test_tg4a_prompt_note.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/model.py src/aiplatform/pipeline_engine/engine_model.py src/aiplatform/pipeline_engine/memory_ops.py
  - pydoclint src/aiplatform/pipeline_engine/model.py src/aiplatform/pipeline_engine/engine_model.py src/aiplatform/pipeline_engine/memory_ops.py
---
# A place in the prompt for the date and the Owner's saved notes

## Goal
Spec v2 §22.5. A later task fills it.
1. model.py: `Prompt` gets a last field `note: str = ""` with the docstring "Code's note beside the Owner's newest message: the time and saved notes. Never stored." `tokens()` counts it. `last_owner_text()` stays without it.
2. engine_model.py, `messages_for`: when `prompt.note` isn't empty, the content of the newest owner turn is its text, a blank line and the note. No other message changes.
3. memory_ops.py: `for_chat(self, thread: dict[str, Any]) -> list[dict[str, Any]]`, under the lock: `[]` when memory is paused or `thread["temporary"]`; else `_expire()` and then `self.memory.items(status="active", scope="owner")`.

## Tests (`tests/aiplatform/test_tg4a_prompt_note.py`)
- With a note, the last user message of `messages_for` ends with it, once, also when tool results follow; earlier owner turns don't have it. With `note=""` the messages are exactly as without the field.
- `tokens()` grows with the note, and `last_owner_text()` doesn't show it.
- `for_chat` with a real `MemoryStore` on an in-memory database: an active item is there; a proposed one, any item while paused, and any item for a temporary chat are not.

## Read only these
- `sed -n '/^class Prompt/,/^class ModelReply/p' src/aiplatform/pipeline_engine/model.py`
- `sed -n '/^def messages_for/,/^def _tool_messages/p' src/aiplatform/pipeline_engine/engine_model.py`
- `sed -n '/    def _expire/,/    def _run/p' src/aiplatform/pipeline_engine/memory_ops.py`
- `sed -n '/    def save/,/    def check_text/p' src/aiplatform/personal/memory.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins. Change an existing file with a short python3 script that replaces the few lines named here, never by writing it again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
