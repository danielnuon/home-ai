---
id: ic4-wants-frame
kind: feature
priority: 30
steps: 10
minutes: 10
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_wants_frame.py
depends_on: [ic1-idea-chat-constants]
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_wants_frame.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_wants_frame.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_wants_frame.py
---
# Idea chat wants_frame: detect "frame it" in any case or spacing

## Goal
Write the body of ``wants_frame`` in ``src/aiplatform/jobs/idea_chat.py`` exactly as its
docstring says. It is true for "frame it" (any case or spacing).

## Read only these
- ``sed -n '/^def wants_frame(/,/^def request_text(/p' src/aiplatform/jobs/idea_chat.py``
  (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines.
- Standard library only. No network, no new files other than the test file.

## Tests to write
1. "frame it" returns True.
2. "FRAME IT" returns True.
3. "Frame It" returns True.
4. "  frame   it  " returns True (extra whitespace).
5. "frame it now" returns False.
6. "frame" returns False.
7. "it" returns False.
8. "" returns False.

## Done when
Every command under ``checks`` passes.
