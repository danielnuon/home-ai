---
id: is6-confirm
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [is5-frame]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is6_confirm.py
checks:
  - python -m pytest -q tests/aiplatform/test_is6_confirm.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is6_confirm.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is6_confirm.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.confirm`

## Goal
Write the bodies of `IdeaSessions.confirm` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). This is the last stub: afterwards delete `_not_written` and drop NoReturn from the typing import, and remove `hashlib` from the `_ = ...` line in new_id if it is still there (keep the import, new_id uses it).

Create tests/aiplatform/test_is6_confirm.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- confirm on a framed session calls write_request(id, idea_chat.request_text(id, framed)) once and returns state "confirmed" with request_rel "requests/x.md"; the stored file matches.
- A second confirm raises ValueError and write_request is not called again.
- Confirming an "asking" session raises ValueError; an unknown id raises KeyError.
- If write_request raises OSError, it propagates and the session stays "framed".
- A full run: start, answer once, answer "frame it", confirm, using only the fakes.

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^class IdeaSessions/,/self._now = now/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def confirm(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
