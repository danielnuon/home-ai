---
id: ic5-request-text
kind: feature
priority: 30
steps: 10
minutes: 10
data_class: public
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_request_text.py
depends_on: [ic1-idea-chat-constants]
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_request_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_request_text.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_request_text.py
---
# Idea chat request_text: render request.md with heading, idea id and framed text

## Goal
Write the body of ``request_text`` in ``src/aiplatform/jobs/idea_chat.py`` exactly as its
docstring says. It renders ``request.md``: a heading, the idea id and the framed text. It
raises ValueError on a blank field.

## Read only these
- ``sed -n '/^def request_text(/,/^def _not_written(/p' src/aiplatform/jobs/idea_chat.py``
  (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``). In each function you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines.
- Standard library only. No network, no new files other than the test file.

## Tests to write
1. A valid idea_id and framed text returns a string with a heading, the id and the text.
2. A blank idea_id raises ValueError.
3. A blank framed text raises ValueError.
4. The heading is "# Request" or similar markdown heading.
5. The idea_id appears in the output.
6. The framed text appears in the output.

## Done when
Every command under ``checks`` passes.
