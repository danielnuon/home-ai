---
id: rr3-review-status
kind: fix
priority: 52
depends_on: [rr2-review-list]
allowed_paths:
  - src/aiplatform/development/review_requests.py
  - tests/aiplatform/test_review_status.py
checks:
  - python -m pytest -q tests/aiplatform/test_review_status.py
  - ruff check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_status.py
  - ruff format --check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_status.py
  - mypy src/aiplatform/development/review_requests.py
---
# Move review requests through their statuses

## Goal
Implement `ReviewRequests.set_status` in `src/aiplatform/development/review_requests.py` exactly as its docstring says. It is the last stub in the file. Tests go in a new file `tests/aiplatform/test_review_status.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/review_requests.py`: `STATUSES`, `TRANSITIONS`, `may_move`, `set_status`, `get`.

## Do
Fixture: copy the `conn` fixture from `tests/aiplatform/test_review_create.py`. One `BEGIN IMMEDIATE` transaction; read the current status inside it. Tests (about 8): every allowed move in `TRANSITIONS` succeeds (parametrize over the table) and stores the status; every disallowed pair raises `ReviewError` (parametrize over `STATUSES x STATUSES` minus allowed); `approved` and `changes_requested` without `review_path` or with `"  "` raise; `review_path` is stored; unknown id raises `KeyError`; status unchanged after a refused move.

## Edge cases (must be tested)
Unknown status `"done"`; same-status move `open -> open` is refused.

## Rules
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. This is the last stub in the file: also delete the `from aiplatform.development._stub import not_written` import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
