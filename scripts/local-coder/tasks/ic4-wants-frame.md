---
id: ic4-wants-frame
kind: feature
risk: R1
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [ic3-parse-questions]
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_ic4_wants_frame.py
checks:
  - python -m pytest -q tests/aiplatform/test_ic4_wants_frame.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic4_wants_frame.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic4_wants_frame.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_chat.py
  - pydoclint src/aiplatform/jobs/idea_chat.py
---
# Idea chat: `wants_frame` and `rounds_left`

## Goal
Write the body of `wants_frame` and `rounds_left` in src/aiplatform/jobs/idea_chat.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines, and its `# noqa: DOC502` comment if it has one. Do not change any docstring, signature, constant or the dataclass: tests/aiplatform/test_pivot_contracts.py pins them. Leave `_not_written` defined while another function still calls it. Standard library only.

Create tests/aiplatform/test_ic4_wants_frame.py with these tests (import from aiplatform.jobs.idea_chat):
- wants_frame is True for "frame it", "Frame it", "  FRAME   it ", "frame it.", "frame it!" and "frame\tit".
- It is False for "frame", "frame it now", "don't frame it", "" and "framed it".
- rounds_left([]) == 3. With 1 planner turn it is 2, with 2 owner turns and 1 planner turn it is 2, and with 4 planner turns it is 0 (never negative).
- In this task, delete the `_not_written` lines in BOTH wants_frame and rounds_left.

## Read only these
- `sed -n 1,45p src/aiplatform/jobs/idea_chat.py`
- `sed -n '/^def wants_frame(/,/^def [a-z]/p' src/aiplatform/jobs/idea_chat.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
