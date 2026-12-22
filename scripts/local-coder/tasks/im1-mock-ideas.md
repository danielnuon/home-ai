---
id: im1-mock-ideas
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [ic4-wants-frame]
allowed_paths:
  - src/control_center/backends/mock/ideas.py
  - tests/control_center/test_im1_mock_ideas.py
checks:
  - python -m pytest -q tests/control_center/test_im1_mock_ideas.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/mock/ideas.py tests/control_center/test_im1_mock_ideas.py
  - ruff format --check src/control_center/backends/mock/ideas.py tests/control_center/test_im1_mock_ideas.py
  - mypy --follow-imports=silent src/control_center/backends/mock/ideas.py
  - pydoclint src/control_center/backends/mock/ideas.py
---
# Idea chat: MockIdeas

## Goal
Write the method bodies of `MockIdeas` in src/control_center/backends/mock/ideas.py exactly as the class docstring says, then delete `_not_written` and the `NoReturn` import (nothing else calls it). Use `aiplatform.jobs.idea_chat.wants_frame` and `rounds_left` (build `IdeaTurn` values from the view's turns to call it), and raise `NotFoundError` / `ConflictError` from `control_center.backends.errors`. Store `IdeaView` values with `model_copy(update=...)`. Do not change any docstring, constant or signature: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test.

Create tests/control_center/test_im1_mock_ideas.py:
- start("x") returns id "idea-mock-1", state "asking", one planner turn "1. Who is it for?\n2. What does done look like?\n3. What must it never do?", rounds_left 2; a second start gives "idea-mock-2".
- get returns what start returned; get("nope") raises NotFoundError.
- answer adds an owner turn and a planner turn (rounds_left 1); after the third planner turn the next answer frames.
- answer("Frame it!") frames at once: state "framed", framed == MOCK_FRAMED, note_rel "drafts/idea-mock-1.md".
- frame then confirm gives state "confirmed" and request_rel "requests/idea-mock-1.md"; confirming again raises ConflictError; confirming an asking idea raises ConflictError; answering a framed idea raises ConflictError; framing a confirmed idea raises ConflictError.

## Read only these
- `sed -n 1,80p src/control_center/backends/mock/ideas.py`
- `cat src/control_center/contract/ideas.py`
- `grep -n "^def \|^class \|^[A-Z_]* =" src/aiplatform/jobs/idea_chat.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
