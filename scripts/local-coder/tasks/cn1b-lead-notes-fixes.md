---
id: cn1b-lead-notes-fixes
kind: fix
risk: R2
priority: 11
steps: 50
minutes: 30
data_class: public
depends_on: [cn1-lead-notes]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_notes.py
  - tests/aiplatform/test_cn1_lead_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_cn1_lead_notes.py
  - ruff check src/aiplatform/pipeline_engine/lead_notes.py tests/aiplatform/test_cn1_lead_notes.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_notes.py tests/aiplatform/test_cn1_lead_notes.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_notes.py
  - pydoclint src/aiplatform/pipeline_engine/lead_notes.py
---
# Chat notes: missing fields, and the errors that hide a path

## Findings
1. The module docstring of src/aiplatform/pipeline_engine/lead_notes.py is a copy of the task's own words ("Chat can't see the vault. Create the new file ...").
2. `due` reads `item["due"]` and `item["area"]`, so an entry without one of them raises KeyError and the Owner gets no list at all.
3. `search` passes on a `snippet` that is not text.
4. No test proves that an error from the service drops its cause, so a note's path could reach a log.

## Goal
1. The module docstring says: """Read-only tools that let the chat lead see the Owner's notes.""", then a blank line and: Chat runs inside Brain's process, so these use Brain's own operations on the vault service (``brain.*``), which never return restricted notes without a passkey, and no passkey proof is ever sent from here.
2. In `due`, use `item.get("due")` and `item.get("area")`.
3. In `search`, a snippet that is not text becomes `""`.
Change nothing else.

## Tests
In tests/aiplatform/test_cn1_lead_notes.py:
- `due` with an entry without `due` and `area`: it is listed, with None for both.
- `search` with a snippet that is a number: `""`. With a hit of class `restricted`: left out.
- In the three tests of `TestCallErrors`, check that the text is exactly `DOWN` (`str(exc.value) == DOWN`) and that `exc.value.__cause__` is None and `exc.value.__suppress_context__` is True. Run each for `due`, `search` and `read`.
- `read` never sends a `proof` key: the recorded request has exactly the keys `op`, `cls` and `rel`.

## Read only these
- `cat src/aiplatform/pipeline_engine/lead_notes.py`
- `sed -n 1,45p tests/aiplatform/test_cn1_lead_notes.py`
- `sed -n '/^class TestCallErrors/,$p' tests/aiplatform/test_cn1_lead_notes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_*contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
