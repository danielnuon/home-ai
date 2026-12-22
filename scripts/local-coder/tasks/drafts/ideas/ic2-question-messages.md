---
id: ic2-question-messages
kind: feature
priority: 30
steps: 10
minutes: 10
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_question_messages.py
depends_on: [ic1-idea-chat-constants]
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_question_messages.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_question_messages.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_question_messages.py
---
# Idea chat question_messages: build system and user messages for clarifying questions

## Goal
Write the body of ``question_messages`` in ``src/aiplatform/jobs/idea_chat.py`` exactly as its
docstring says. It builds the system and user messages that ask for at most MAX_QUESTIONS
numbered questions. The idea and the answers are passed as untrusted JSON data, and tools and
promotion are forbidden.

## Read only these
- ``sed -n '/^def question_messages(/,/^def parse_questions(/p' src/aiplatform/jobs/idea_chat.py``
  (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines.
- Standard library only. No network, no new files other than the test file.

## Tests to write
1. Empty turns: returns a list with a system message and a user message containing the idea.
2. One turn (owner answer): the user message includes the idea and the owner's answer.
3. Two turns: the user message includes the idea and both owner answers.
4. Three turns: the user message includes the idea and all three owner answers.
5. The system message mentions MAX_QUESTIONS and forbids tools and promotion.
6. The returned messages are dicts with "role" and "content" keys.

## Done when
Every command under ``checks`` passes.
