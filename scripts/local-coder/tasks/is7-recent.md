---
id: is7-recent
kind: feature
risk: R1
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [is6-confirm]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is7_recent.py
checks:
  - python -m pytest -q tests/aiplatform/test_is7_recent.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is7_recent.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is7_recent.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: `IdeaSessions.recent`

## Goal
In src/aiplatform/jobs/idea_sessions.py write the body of `IdeaSessions.recent` exactly as its docstring says. Delete its `raise NotImplementedError(...)` line and its `# noqa: DOC501, DOC503 ...` comment. Leave `revise` alone. Take each file's text as UTF-8; `OSError` and `ValueError` (a decode error is one) mean the file is skipped.

## Tests
Create tests/aiplatform/test_is7_recent.py:
Write session files with `to_json` straight into tmp_path.
- Three sessions come back newest id first; limit 2 gives the newest two; limit 0 gives [].
- A missing store gives [] and is not created.
- Skipped, with the good session still returned: a file that isn't JSON, one with bytes that aren't UTF-8, one with version 2, one whose stored id differs from its name, and a folder named like a session file.
- Skipped names leave room: with limit 1 and a broken newest file, the next good session is returned.
- Names that aren't ids are ignored: "notes.json", "idea-20260102-030405-ABCDEF.json", "idea-20260102-030405-abcdef.json.tmp", and an id with Arabic-Indic digits (U+0660 to U+0669).

## Read only these
- `sed -n '/^class IdeaSession:/,/^def frame_messages/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/    def recent(/,/    def revise(/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^import/,/^SESSION_VERSION/p' src/aiplatform/jobs/idea_sessions.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
