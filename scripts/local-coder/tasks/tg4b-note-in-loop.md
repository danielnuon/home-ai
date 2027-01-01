---
id: tg4b-note-in-loop
kind: feature
risk: R2
priority: 23
steps: 60
minutes: 40
data_class: public
depends_on: [tg4a-prompt-note]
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
Spec v2 §22.5. `turn_note.py`, `Prompt.note` and `MemoryOps.for_chat` are there; use them.
1. lead_loop.py: `LeadLoop` gets `self.saved_notes: Callable[[dict[str, Any]], list[dict[str, Any]]] = lambda _thread: []`. `_prompt` sets `note` from `self.store.clock().astimezone()` and `chosen(self.saved_notes(thread), <the newest owner text>)`. An exception from `saved_notes` means no notes, never a failed reply.
   In CHAT_RULES, "you can't see the time, the Owner's calendar" becomes "you can't see the Owner's calendar", and before "You can always think" add: "Brain adds a note to the newest message with the time and what the Owner asked you to remember: use it when it matters, and don't mention the note. "
2. standin.py, `assemble`: `loop.saved_notes = memory.for_chat`.


## Tests (`tests/aiplatform/test_tg4b_note_in_loop.py`)
With `build_standin` and a scripted model that keeps its prompts, as in test_wl11_chat_lookup.py:
- A pinned note and the year of a fixed `clock` are in the prompt's `note`.
- After the reply no stored turn holds the note, so the writer of web searches, which reads stored turns, never sees it.
- Paused memory and a temporary chat: the date and no saved note. A `saved_notes` that raises: the date, and a reply.

## Read only these
- `cat src/aiplatform/pipeline_engine/turn_note.py`
- `sed -n '/    def _prompt/,/    def _last_shown/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^CHAT_RULES/,/^FOLLOW_UP/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^def assemble/,/^def build_standin/p' src/aiplatform/pipeline_engine/standin.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins. Change an existing file with a short python3 script that replaces the few lines named here, never by writing it again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
