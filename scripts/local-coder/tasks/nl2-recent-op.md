---
id: nl2-recent-op
kind: feature
risk: R2
priority: 8
steps: 60
minutes: 40
data_class: public
depends_on: [nl1-recent-notes]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_nl2_recent_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_nl2_recent_op.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_nl2_recent_op.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_nl2_recent_op.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: brain.recent

## Goal
Brain can't show a capture or a draft after it was saved, because neither is in any rollup list. Add the operation `brain.recent` to src/aiplatform/aivault/service.py.

1. A method `brain_recent(self, request: Json) -> Json` on `VaultService`, next to `brain_today`. `folder = _text(request, "folder", 32)`; a folder not in `listings.RECENT_FOLDERS` raises `Refusal("bad_request", "folder must be captures or drafts")`. For each class in `BRAIN_CLASSES` take `self.index(cls)` and, under `self._locks[cls]`, `listings.recent_notes(index.conn, folder)`. Add `"cls": cls.name.lower()` to each entry.
2. Leave out an entry whose `area` is a known area of a restricted class (`AREAS[area][1]` not in `BRAIN_CLASSES`), as `_merged` does.
3. Sort all entries by `written`, newest first, then `cls`, then `rel`; cut to `listings.RECENT_MAX`. Return `{"notes": [...]}`.
4. Add it to the Brain part of the table in `handle`, and nowhere else. Do not add it to `AUDITED`.
5. Import with `from aiplatform.aivault import listings`. tests/aiplatform/test_pivot_contracts.py pins this file's constants and class docstrings: change none, and never edit that file.

Create tests/aiplatform/test_nl2_recent_op.py. Import the fixture and names: `from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401`.
- After a `brain.capture` in `home-yard` and `vault.refresh()`, `brain.recent` with `captures` has that title, class and area.
- A note written in `internal/drafts/` shows under `drafts` and not under `captures`.
- A note in `restricted/drafts/` never shows. A note in `internal/drafts/` with `area: health` does not show.
- `TOOLS`, `OTHER` and a `jobs_uid` get `forbidden`.
- A missing folder, `notes` and `["captures"]` give `bad_request`.

## Read only these
- `cat src/aiplatform/aivault/listings.py`
- `sed -n 44,75p src/aiplatform/aivault/service.py`
- `grep -n "def handle" -A32 src/aiplatform/aivault/service.py`
- `grep -n "def _merged" -A18 src/aiplatform/aivault/service.py`
- `grep -n "def brain_today" -A14 src/aiplatform/aivault/service.py`
- `sed -n 1,42p tests/aiplatform/test_aivault_service.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
