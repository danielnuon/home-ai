---
id: ic3-parse-questions
kind: feature
risk: R1
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [ic2-question-messages]
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_ic3_parse_questions.py
checks:
  - python -m pytest -q tests/aiplatform/test_ic3_parse_questions.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic3_parse_questions.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic3_parse_questions.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_chat.py
  - pydoclint src/aiplatform/jobs/idea_chat.py
---
# Idea chat: `parse_questions`

## Goal
Write the body of `parse_questions` in src/aiplatform/jobs/idea_chat.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines, and its `# noqa: DOC502` comment if it has one. Do not change any docstring, signature, constant or the dataclass: tests/aiplatform/test_pivot_contracts.py pins them. Leave `_not_written` defined while another function still calls it. Standard library only.

Create tests/aiplatform/test_ic3_parse_questions.py with these tests (import from aiplatform.jobs.idea_chat):
- "1. Who uses it?\n2) How often?" gives ["Who uses it?", "How often?"].
- Leading spaces and trailing spaces on a line are allowed; prose lines before and after are ignored.
- Five numbered lines give only the first three (MAX_QUESTIONS).
- "1.no space" is not a question (it needs whitespace after the dot). "1. " (nothing after it) is not a question either.
- A reply with no numbered line, and "", raise ValueError.
- A Hypothesis property (max_examples=200): for 1 to 6 generated non-blank single-line texts with no line breaks, joining them as "N. text" lines gives back the first min(n, 3) stripped texts.

## Read only these
- `sed -n 1,45p src/aiplatform/jobs/idea_chat.py`
- `sed -n '/^def parse_questions(/,/^def [a-z]/p' src/aiplatform/jobs/idea_chat.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
