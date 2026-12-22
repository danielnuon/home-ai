---
id: ic1-idea-chat-constants
kind: feature
priority: 30
steps: 10
minutes: 10
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_constants.py
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_constants.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_constants.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_constants.py
---
# Idea chat constants and dataclass: pin MAX_QUESTIONS, MAX_ROUNDS, IdeaTurn

## Goal
Write tests for the constants ``MAX_QUESTIONS``, ``MAX_ROUNDS`` and the ``IdeaTurn`` dataclass
in ``src/aiplatform/jobs/idea_chat.py``. Do not change any docstring, signature, constant or
dataclass (pinned by ``tests/aiplatform/test_pivot_contracts.py``).

## Read only these
- ``sed -n '1,30p' src/aiplatform/jobs/idea_chat.py`` (constants and dataclass).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``).
- Standard library only. No network, no new files other than the test file.

## Tests to write
1. ``MAX_QUESTIONS`` equals 3.
2. ``MAX_ROUNDS`` equals 3.
3. ``IdeaTurn`` is a dataclass with ``role: str`` and ``text: str`` fields.
4. An ``IdeaTurn(role="owner", text="hello")`` creates correctly and is hashable.
5. ``IdeaTurn`` fields are positional-only in construction (dataclass default).

## Done when
Every command under ``checks`` passes.
