---
id: is4-answer
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [is3-start-get]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is4_answer.py
checks:
  - python -m pytest -q tests/aiplatform/test_is4_answer.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.answer`

## Goal
Write the bodies of `IdeaSessions.answer` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). Leave `_not_written` defined. Until is5 lands, frame raises NotImplementedError: test the frame hand-off by subclassing IdeaSessions in the test and overriding frame to return a marker session.

Create tests/aiplatform/test_is4_answer.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- An answer appends an owner turn, asks again (messages equal question_messages(idea, turns)) and appends the planner turn; the saved file matches.
- "frame it", " Frame it! " and "FRAME IT." hand off to frame without calling ask.
- After three planner turns (rounds_left 0), the next answer hands off to frame without calling ask.
- Blank text raises ValueError; a "framed" session raises ValueError; an unknown id raises KeyError.
- If ask raises RuntimeError, the error propagates and the stored file is unchanged.

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^class IdeaSessions/,/self._now = now/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def answer(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
