---
id: ic3-parse-questions
kind: feature
priority: 30
steps: 10
minutes: 10
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_parse_questions.py
depends_on: [ic1-idea-chat-constants]
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_parse_questions.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_parse_questions.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_parse_questions.py
---
# Idea chat parse_questions: extract numbered questions from a reply

## Goal
Write the body of ``parse_questions`` in ``src/aiplatform/jobs/idea_chat.py`` exactly as its
docstring says. It returns at most MAX_QUESTIONS numbered lines, and raises ValueError when
there are none.

## Read only these
- ``sed -n '/^def parse_questions(/,/^def wants_frame(/p' src/aiplatform/jobs/idea_chat.py``
  (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines.
- Standard library only. No network, no new files other than the test file.

## Tests to write
1. A reply with three numbered questions returns exactly three strings.
2. A reply with one numbered question returns one string.
3. A reply with four numbered questions returns only three (MAX_QUESTIONS cap).
4. A reply with no numbered lines raises ValueError.
5. A reply with only text, no numbers, raises ValueError.
6. A reply with "1. " prefix extracts the question text without the number prefix.

## Done when
Every command under ``checks`` passes.
