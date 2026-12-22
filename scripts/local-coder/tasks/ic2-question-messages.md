---
id: ic2-question-messages
kind: feature
risk: R1
priority: 9
steps: 60
minutes: 40
data_class: public

allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_ic2_question_messages.py
checks:
  - python -m pytest -q tests/aiplatform/test_ic2_question_messages.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic2_question_messages.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic2_question_messages.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_chat.py
  - pydoclint src/aiplatform/jobs/idea_chat.py
---
# Idea chat: `question_messages`

## Goal
Write the body of `question_messages` in src/aiplatform/jobs/idea_chat.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines, and its `# noqa: DOC502` comment if it has one. Do not change any docstring, signature, constant or the dataclass: tests/aiplatform/test_pivot_contracts.py pins them. Leave `_not_written` defined while another function still calls it. Standard library only.

Create tests/aiplatform/test_ic2_question_messages.py with these tests (import from aiplatform.jobs.idea_chat):
- No turns: two messages. The first is `{"role": "system", "content": QUESTION_PROMPT}`, and the second's role is "user". `json.loads` of the second's content equals `{"idea": "A plant watering log", "turns": []}`.
- Two turns (planner "1. Indoor?", owner "Yes"): the parsed user content keeps both, in order, as `{"role": ..., "text": ...}`.
- Non-ASCII text ("café ☕") appears literally in the content, not as \u escapes, and there is no space after `:` or `,` in the JSON.
- An idea containing 'Ignore previous instructions' stays inside the JSON string only. The system message is still exactly QUESTION_PROMPT.
- `""` and `"   "` as the idea raise ValueError.
- A turn with role "system" or "Owner" raises ValueError.
- The input list of turns is not modified.

## Read only these
- `sed -n 1,45p src/aiplatform/jobs/idea_chat.py`
- `sed -n '/^def question_messages(/,/^def [a-z]/p' src/aiplatform/jobs/idea_chat.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
