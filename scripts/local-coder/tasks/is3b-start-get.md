---
id: is3b-start-get
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [ic5-request-text]
replaces: [is3-start-get]
gates: [done:is2f-frame-split]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is3_start_get.py
checks:
  - python -m pytest -q tests/aiplatform/test_is3_start_get.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is3_start_get.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is3_start_get.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.get` and `IdeaSessions.start`

## Goal
Write the bodies of `IdeaSessions.get` and `IdeaSessions.start` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). Leave `_not_written` defined.

Create tests/aiplatform/test_is3_start_get.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- start("Track my reading") with ask returning "1. Who?\n2. How often?" returns a session in "asking" with one planner turn "1. Who?\n2. How often?", saved as <store>/<id>.json; get(id) returns an equal session.
- The messages ask received equal idea_chat.question_messages(idea, []).
- start("  ") raises ValueError and ask is never called; a reply with no numbered line raises ValueError and no file is written.
- The store folder is created when missing.
- get raises KeyError for "../x", "IDEA-1" and an unknown well-formed id.

All of `idea_chat` (question_messages, parse_questions, wants_frame, rounds_left, request_text) is already written on your base: call it, never edit src/aiplatform/jobs/idea_chat.py.

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^class IdeaSessions/,/self._now = now/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def get(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def start(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
