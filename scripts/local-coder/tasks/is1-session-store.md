---
id: is1-session-store
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
gates: [ideas-merged]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is1_session_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_is1_session_store.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is1_session_store.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is1_session_store.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `new_id`, `to_json` and `from_json`

## Goal
Write the bodies of `new_id`, `to_json` and `from_json` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). Leave `_not_written` defined.

Create tests/aiplatform/test_is1_session_store.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- new_id("x", fixed) is "idea-20260102-030405-" plus the first 6 hex of sha256("x"), and matches ^[a-z0-9][a-z0-9-]{0,63}$.
- to_json then from_json gives back an equal IdeaSession with two turns, state "framed" and non-ASCII text ("café").
- to_json output ends with one newline and has "version": 1.
- from_json raises ValueError for: "[]", version 2, a missing "idea", a non-string "framed", a turn role "admin", state "done". The message never contains the bad value (use a distinctive value like "zzsecret").
- A Hypothesis property (max_examples=100): for any text idea and any list of up to 4 (role in ROLES, text) turns, from_json(to_json(s)) == s.

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def new_id(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def to_json(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def from_json(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
