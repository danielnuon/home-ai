---
id: ia1-session-ideas
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [is6-confirm]
allowed_paths:
  - src/control_center/backends/ideas.py
  - tests/control_center/test_ia1_session_ideas.py
checks:
  - python -m pytest -q tests/control_center/test_ia1_session_ideas.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/ideas.py tests/control_center/test_ia1_session_ideas.py
  - ruff format --check src/control_center/backends/ideas.py tests/control_center/test_ia1_session_ideas.py
  - mypy --follow-imports=silent src/control_center/backends/ideas.py
  - pydoclint src/control_center/backends/ideas.py
---
# Idea chat: SessionIdeas adapter

## Goal
Write `to_view` and the `SessionIdeas` method bodies in src/control_center/backends/ideas.py exactly as their docstrings say, then delete `_not_written` and the `NoReturn` import. Errors come from `control_center.backends.errors`. Do not change any docstring, constant or signature: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test.

Create tests/control_center/test_ia1_session_ideas.py with a real `IdeaSessions` (tmp_path store, fake `ask` popping canned replies, fake `save_note` and `write_request`, fixed clock):
- start returns an IdeaView with state "asking", the planner turn and rounds_left 2.
- get of an unknown id raises NotFoundError with "No such idea."
- answer with "" raises ConflictError; answering a framed idea raises ConflictError.
- A planner reply with no numbered question on start raises RefusedError with the documented message.
- An unreadable frame reply raises RefusedError and the idea stays "asking".
- frame then confirm returns "confirmed" with request_rel from the fake; a second confirm raises ConflictError.
- to_view maps every field and rounds_left.

## Read only these
- `sed -n 1,95p src/control_center/backends/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `grep -n "^def \|^class \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
