---
id: bv1b-brief-op
kind: feature
risk: R2
priority: 10
steps: 60
minutes: 40
data_class: public
depends_on: [bv1a-brief-notes]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - src/aiplatform/aivault/__main__.py
  - tests/aiplatform/test_bv1b_brief_op.py
checks:
  - python -m pytest -q tests/aiplatform/test_bv1b_brief_op.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_nl2_recent_op.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py tests/aiplatform/test_bv1b_brief_op.py
  - ruff format --check src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py tests/aiplatform/test_bv1b_brief_op.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py
  - pydoclint src/aiplatform/aivault/service.py src/aiplatform/aivault/__main__.py
---
# Vault service: brief.notes for the scheduler only

## Goal
The daily brief runs in the scheduler, which is root, and the vault service refuses root everything today. Give it one operation and nothing more.

1. src/aiplatform/aivault/service.py: a field on `VaultService` after `jobs_uid`: `brief_uid: int | None = None`, with the docstring `"""The scheduler that writes the daily brief (root); None turns it off. It gets one op."""`.
2. A method `brief_notes(self, _request: Json) -> Json`: for each class in `BRAIN_CLASSES`, under `self._locks[cls]` after `self.index(cls)`, `listings.brief_notes(index.conn)`, each entry with `"cls": cls.name.lower()`. Leave out an entry whose `area` is a known area of a restricted class, as `brain_recent` does: the brief is shown in Brain without a passkey. Return `{"notes": [...]}`, public first, each class in the order given.
3. In `handle`, after the `jobs_uid` lines: when `brief_uid` is not None and not already in `table`, `table[self.brief_uid] = {"brief.notes": self.brief_notes}`. No other caller gets it.
4. Do not add it to `AUDITED`: it is a read with no body text, like Brain's reads, and that constant is pinned.
5. In the module docstring, change "Everyone else, root included, is ``forbidden``." to say that root gets one list, the open notes for the daily brief, and nothing else, and everyone else is ``forbidden``. Never edit tests/aiplatform/test_pivot_contracts.py; change no class docstring and no constant.
6. src/aiplatform/aivault/__main__.py: `parser.add_argument("--brief-user", default="root", help="the scheduler that writes the daily brief; '' for none")`, passed as `brief_uid=pwd.getpwnam(args.brief_user).pw_uid if args.brief_user else None`.

Create tests/aiplatform/test_bv1b_brief_op.py, importing from tests/aiplatform/test_aivault_service.py as tests/aiplatform/test_nl2_recent_op.py does; set `vault.brief_uid = 0`.
- Root gets the open notes of public and internal with their class; the restricted project never shows; an internal task with `area: health` does not show.
- Root asking for each other op (`brain.areas`, `brain.note`, `job.read`, `job.draft`, `brain.capture`) is `forbidden`.
- `BRAIN`, `TOOLS` and a `jobs_uid` asking for `brief.notes` are `forbidden`.
- With `brief_uid` None, root is `forbidden`. With `brief_uid = BRAIN`, Brain keeps its own ops and does not get `brief.notes`.

## Read only these
- `sed -n 1,17p src/aiplatform/aivault/service.py`
- `grep -n "    jobs_uid: int" -A5 src/aiplatform/aivault/service.py`
- `grep -n "def handle" -A35 src/aiplatform/aivault/service.py`
- `grep -n "def brain_recent" -A22 src/aiplatform/aivault/service.py`
- `sed -n 88,112p src/aiplatform/aivault/__main__.py`
- `sed -n 1,25p tests/aiplatform/test_nl2_recent_op.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never print or put a title, an id or a path from a row or note in an error message unless the docstring says so.

## Done when
Every check above passes in /work. Then submit.
