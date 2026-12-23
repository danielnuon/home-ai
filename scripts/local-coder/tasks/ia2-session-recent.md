---
id: ia2-session-recent
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [ia1-session-ideas, is8-revise]
allowed_paths:
  - src/control_center/backends/ideas.py
  - tests/control_center/test_ia2_session_recent.py
checks:
  - python -m pytest -q tests/control_center/test_ia2_session_recent.py tests/aiplatform/test_pivot_contracts.py tests/control_center/test_ia1_session_ideas.py
  - ruff check src/control_center/backends/ideas.py tests/control_center/test_ia2_session_recent.py
  - ruff format --check src/control_center/backends/ideas.py tests/control_center/test_ia2_session_recent.py
  - mypy --follow-imports=silent src/control_center/backends/ideas.py
  - pydoclint src/control_center/backends/ideas.py
---
# Idea chat: list and revise on the real sessions

## Goal
In src/control_center/backends/ideas.py write the bodies of `SessionIdeas.recent` and `SessionIdeas.revise` in place of their `raise NotImplementedError(...)` lines, as their docstrings, the class docstring and the `Ideas` protocol say. `recent` calls `self._sessions.recent` with `IDEAS_SHOWN` and builds an `IdeaList` of `IdeaRow(id, title=idea_sessions.idea_title(idea), state)`. Reach the constant as `contract.IDEAS_SHOWN` after `from control_center.contract import ideas as contract`. `revise` makes the same checks as `answer` before calling, for the state "framed" and a text that is not blank.

## Tests
Create tests/control_center/test_ia2_session_recent.py:
Use a real `IdeaSessions` as tests/control_center/test_ia1_session_ideas.py does.
- recent on an empty store gives an empty list; two ideas come newest first (two clock times) with id, title and state only.
- The title is the first line with text in it, cut to 80 characters.
- recent asks for IDEAS_SHOWN sessions (a fake session store that records `limit`).
- revise of a framed idea returns the new framed text and both new turns.
- revise of an asking or confirmed idea and a blank change raise ConflictError and don't call the model; an unknown id raises NotFoundError("No such idea.").
- A reply that can't be read raises RefusedError with the documented words, and `get` still returns the earlier framed text.

## Read only these
- `cat src/control_center/backends/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `sed -n '/    def recent(/,/    def get(/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n 1,70p tests/control_center/test_ia1_session_ideas.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
