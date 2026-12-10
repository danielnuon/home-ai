---
id: rr2-review-list
kind: fix
priority: 51
depends_on: [rr1-review-create]
allowed_paths:
  - src/aiplatform/development/review_requests.py
  - tests/aiplatform/test_review_list.py
checks:
  - python -m pytest -q tests/aiplatform/test_review_list.py
  - ruff check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_list.py
  - ruff format --check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_list.py
  - mypy src/aiplatform/development/review_requests.py
---
# List a work item's review requests

## Goal
Implement `ReviewRequests.for_work_item` in `src/aiplatform/development/review_requests.py` exactly as its docstring says. Tests go in a new file `tests/aiplatform/test_review_list.py`. Phase 11, decision 235.

## Read
In `src/aiplatform/development/review_requests.py`: `for_work_item`, `get`, `create` and the `ReviewRequest` dataclass.

## Do
Fixture: the `conn` fixture from `tests/aiplatform/test_review_create.py` (copy it). Reuse the row-to-dataclass code `get` uses (factor it into a private `_row(row)` helper if `get` builds it inline). Tests (about 5): unknown id gives `[]`; order is creation order even when ids sort the other way; superseded rows are included; another work item's rows are excluded; finding-owned rows are excluded.

## Edge cases (must be tested)
Three requests created in a row; one with a `finding_id` and no work item.

## Rules
- Read only what "Read" lists; use `grep -n "def \|^class\|^[A-Z_]* = \|^[A-Z_]*:" <file>` and `sed -n` for ranges. Do not read other modules.
- Implement exactly what the docstring says; do not change any signature, constant or docstring (except deleting the stub lines below).
- In each function you write, delete its `_ = ...` line and its `not_written(...)` call. Other stubs in the file still use `not_written`; keep its import.
- Every test needs a one-line docstring. Write the test file in two or three parts. Finish with `ruff format` and `ruff check --fix`.
- When a function you write raises, keep its Google-style `Raises:` section and remove a `# noqa: DOC502 ...` comment on it if the body now raises directly.

## Do not
Change any file outside `allowed_paths`.

## Done when
Every command under `checks` passes.
