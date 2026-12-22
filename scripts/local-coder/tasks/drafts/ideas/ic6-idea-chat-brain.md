---
id: ic6-idea-chat-brain
kind: feature
priority: 30
steps: 15
minutes: 15
data_class: public
risk: R2
allowed_paths:
  - src/aiplatform/jobs/idea_chat.py
  - tests/aiplatform/test_idea_chat_brain.py
depends_on: [ic1-idea-chat-constants, ic2-question-messages, ic3-parse-questions, ic4-wants-frame, ic5-request-text]
checks:
  - python -m pytest -q tests/aiplatform/test_idea_chat_brain.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_brain.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py tests/aiplatform/test_idea_chat_brain.py
---
# Idea chat Brain integration: add the idea conversation to the "New work" flow

## Goal
Write tests for the Brain integration of the idea chat flow. The Owner writes a loose idea in
Brain. The planner persona asks at most three clarifying questions per round, for at most three
rounds. The Owner may answer, or say "frame it" at any time. The idea is then framed with the
existing ``aiplatform.jobs.idea_frame.framing_messages`` and ``frame_draft`` (queued tasks ii1
and ii2). It is saved as an internal vault note ``type: idea`` through the aivault client
(never by opening vault files), and shown to the Owner. The Owner confirms it, which writes a
factory request ``queue/work/<wi>/request.md`` (spec v2 §9.3.1 step 1), or keeps editing.

## Read only these
- ``ls src/control_center/backends`` (existing routes).
- ``grep -n "new.work\|new_work\|ideas" -ri src/control_center/*.py | head`` (existing routes).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_pivot_contracts.py``).
- Standard library only. No network, no new files other than the test file.
- This spec has ``risk: R2`` because it writes a request.

## Tests to write
1. The idea chat flow starts with the owner's initial idea text.
2. The planner asks up to MAX_QUESTIONS questions in the first round.
3. The owner answers questions; the planner asks again (up to MAX_ROUNDS).
4. The owner says "frame it" (case-insensitive, whitespace-tolerant).
5. The framed text is rendered as request.md via ``request_text``.
6. A blank idea_id or blank framed text raises ValueError.
7. The flow stops after MAX_ROUNDS even if the owner keeps answering.
8. The conversation turns are tracked as ``IdeaTurn`` objects.

## Done when
Every command under ``checks`` passes.
