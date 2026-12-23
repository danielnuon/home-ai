---
id: is8-revise
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [is7-recent]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is8_revise.py
checks:
  - python -m pytest -q tests/aiplatform/test_is8_revise.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is8_revise.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is8_revise.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.revise`

## Goal
In src/aiplatform/jobs/idea_sessions.py write the body of `IdeaSessions.revise` exactly as its docstring says. Delete its `raise NotImplementedError(...)` line and its `# noqa: DOC502, DOC503 ...` comment. `frame` already parses, renders and saves: move the part both need into one private method and call it from both, so `frame` behaves exactly as before. Build the messages as `[{"role": "system", "content": REVISE_PROMPT}, frame_messages(...)[1]]`.

## Tests
Create tests/aiplatform/test_is8_revise.py:
Use made-up ideas, a clock that returns datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, an `ask` that pops canned replies and records the messages it got, and a `save_note` that records its arguments and returns "drafts/x.md".
- Revising a framed session returns state "framed" with the new framed text; its turns are the old ones, then a planner turn with the previous framed text, then an owner turn with the change; the stored file holds the same.
- The messages asked are exactly two: the system text is REVISE_PROMPT, and the second equals the second of `frame_messages(idea, new turns)`.
- save_note got `f"{id}.md"` and the note text with the new framed body; note_rel is what it returned.
- Revising twice keeps both changes in order.
- A blank or whitespace-only change, an "asking" session and a "confirmed" one raise ValueError and never call `ask`; an unknown id raises KeyError.
- A reply that can't be parsed, and an `ask` that raises RuntimeError, leave the stored file's bytes unchanged and never call save_note.
- `frame` still asks with FRAME_PROMPT.

## Read only these
- `sed -n '/^FRAME_PROMPT/,/^Ask/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^def frame_messages/,/^def _split/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/    def revise(/,/    def get(/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/    def frame(/,/    def confirm(/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n 1,60p tests/aiplatform/test_is5_frame.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
