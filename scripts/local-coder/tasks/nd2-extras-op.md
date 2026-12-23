---
id: nd2-extras-op
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
gates: [done:nd1-brief-extras, done:bv1b-brief-op]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_nd2_extras_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_nd2_extras_op.py tests/aiplatform/test_bv1b_brief_op.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_nd2_extras_op.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_nd2_extras_op.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: brief.extras for the scheduler only

## Goal
Let the daily brief ask for the lists in src/aiplatform/aivault/extras.py (already in your checkout).

In src/aiplatform/aivault/service.py:
1. A method `brief_extras(self, request: Json) -> Json` next to `brief_notes`. `day = _text(request, "today", 10)`, read with `date.fromisoformat`; a bad date raises `Refusal("bad_request", "today must be a date")` `from None`. For each class in `BRAIN_CLASSES`, under `self._locks[cls]` after `self.index(cls)`, call `extras.nudges` and `extras.renewals` with `_HIDDEN_AREAS` and the date. Each entry also gets `"cls": cls.name.lower()`. Return `{"nudges": [...], "renewals": [...]}`, public first.
2. In `handle`, the `brief_uid` table gets `"brief.extras": self.brief_extras` beside `brief.notes`. No other caller gets it. Do not add it to `AUDITED`.
3. The module docstring's sentence about root names both lists: the open notes, and the reminders and warranty dates.

## Tests
Create tests/aiplatform/test_nd2_extras_op.py.
Build the vault as tests/aiplatform/test_bv1b_brief_op.py does, with `vault.brief_uid = 0`. Write notes with `_note` and set their file time with `os.utime` before `vault.refresh()`.
- Root gets an internal task that has a `next_action` and was touched 5 days ago under `nudges`, and an asset whose warranty ends in 10 days under `renewals`, each with its class.
- The same two notes in `restricted/`, and in `internal/` with `area: health`, never show.
- `BRAIN`, `TOOLS` and a `jobs_uid` get `forbidden`; so does root when `brief_uid` is None.
- `today` missing, a number, `"2026-13-01"` and `"yesterday"` give `bad_request`.
- Nothing is sent to `vault.audit`.

## Read only these
- `grep -n "def brief_notes" -A18 src/aiplatform/aivault/service.py`
- `grep -n "def handle" -A40 src/aiplatform/aivault/service.py`
- `sed -n 1,17p src/aiplatform/aivault/service.py`
- `grep -n "^def " -A3 src/aiplatform/aivault/extras.py`
- `sed -n 1,45p tests/aiplatform/test_bv1b_brief_op.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
