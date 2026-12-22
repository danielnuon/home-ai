---
id: ic5-request-text
kind: feature
risk: R1
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [ic4-wants-frame]
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_ic5_request_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_ic5_request_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic5_request_text.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_ic5_request_text.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_chat.py
  - pydoclint src/aiplatform/jobs/idea_chat.py
---
# Idea chat: `request_text`

## Goal
Write the body of `request_text` in src/aiplatform/jobs/idea_chat.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines, and its `# noqa: DOC502` comment if it has one. Do not change any docstring, signature, constant or the dataclass: tests/aiplatform/test_pivot_contracts.py pins them. Leave `_not_written` defined while another function still calls it. Standard library only.

Create tests/aiplatform/test_ic5_request_text.py with these tests (import from aiplatform.jobs.idea_chat):
- request_text("## Problem\nX\n", "plant-log-1") == "# Request from idea plant-log-1\n\n## Problem\nX\n".
- Surrounding blank lines in framed are stripped, and the result ends with exactly one newline.
- A blank or whitespace-only framed raises ValueError.
- The ids "", "Plant", "-x", "a/b", "a b", "a\n" and a 65-character id raise ValueError. "a", "0x" and a 64-character id are accepted. The error message contains neither value.
- In this task, also delete the now unused `_not_written` helper and `NoReturn` import once no function calls it.

## Read only these
- `sed -n 1,45p src/aiplatform/jobs/idea_chat.py`
- `sed -n '/^def request_text(/,/^def [a-z]/p' src/aiplatform/jobs/idea_chat.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
