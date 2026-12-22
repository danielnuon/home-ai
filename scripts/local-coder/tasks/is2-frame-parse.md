---
id: is2-frame-parse
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 50
data_class: public
depends_on: [is1-session-store]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is2_frame_parse.py
checks:
  - python -m pytest -q tests/aiplatform/test_is2_frame_parse.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is2_frame_parse.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is2_frame_parse.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `frame_messages`, `parse_frame` and `note_text`

## Goal
Write the bodies of `frame_messages`, `parse_frame` and `note_text` in src/aiplatform/jobs/idea_sessions.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comments. Do not change any docstring, signature, constant or class field: tests/aiplatform/test_pivot_contracts.py pins them. Never edit that pin test. Standard library only (json, hashlib, re as needed; add imports at the top). Leave `_not_written` defined.

Create tests/aiplatform/test_is2_frame_parse.py (import from aiplatform.jobs.idea_sessions and aiplatform.jobs.idea_chat). Use made-up ideas, a fixed datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, and fakes: an `ask` that pops canned replies from a list and records the messages it got, a `save_note` and `write_request` that record their arguments and return "drafts/x.md" and "requests/x.md". Tests:
- frame_messages gives a system message equal to FRAME_PROMPT and a user message whose json.loads has "idea" and "turns" with role/text pairs; separators are compact.
- frame_messages raises ValueError for "  ".
- parse_frame reads a well-formed reply with two assumptions; prefixes in lower case and extra blank and prose lines also work.
- "ASSUMPTION: a|TEST: b" and "assumption: a  |  test: b" both give ("a", "b"); a line with "|" inside the test keeps the rest of the line as the test.
- Only the first PROBLEM and first RECOMMENDATION count; seven assumption lines keep five.
- ValueError for: no PROBLEM, no RECOMMENDATION, no assumption, an assumption without "| TEST:", "PROBLEM:" with nothing after it.
- note_text starts with the documented front matter (type: idea, the id, created as fixed.isoformat()), uses the first non-blank idea line cut to 80 characters as the "# " title, and ends with framed (one trailing newline).

## Read only these
- `sed -n 1,75p src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def frame_messages(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def parse_frame(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/def note_text(/,/^    def \|^def /p' src/aiplatform/jobs/idea_sessions.py`
- `grep -n "^def \|^    def \|^[A-Z_]* =" src/aiplatform/jobs/idea_sessions.py src/aiplatform/jobs/idea_chat.py src/aiplatform/jobs/idea_frame.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
