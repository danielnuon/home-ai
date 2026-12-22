---
id: is5-frame
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [is4-answer]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is5_frame.py
checks:
  - python -m pytest -q tests/aiplatform/test_is5_frame.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is5_frame.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is5_frame.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.frame`

## Goal
Write the bodies of `IdeaSessions.frame` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). Leave `_not_written` defined.

Create tests/aiplatform/test_is5_frame.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- With a well-formed framing reply, frame returns state "framed", framed equal to idea_frame.frame_draft of the parsed parts, note_rel "drafts/x.md"; save_note got (f"{id}.md", note_text(session, framed, fixed)).
- The messages ask received equal frame_messages(idea, turns).
- Framing an already framed session asks again and replaces framed.
- An unparseable reply raises ValueError, save_note is not called and the stored file is unchanged.
- A "confirmed" session raises ValueError; an unknown id raises KeyError.
- answer("frame it") on an asking session now returns a framed session end to end.

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^class IdeaSessions/,/self._now = now/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def frame(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
