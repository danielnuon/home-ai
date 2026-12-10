---
id: rr1-review-create
kind: fix
priority: 50
allowed_paths:
  - src/aiplatform/development/review_requests.py
  - tests/aiplatform/test_review_create.py
checks:
  - python -m pytest -q tests/aiplatform/test_review_create.py
  - ruff check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_create.py
  - ruff format --check src/aiplatform/development/review_requests.py tests/aiplatform/test_review_create.py
  - mypy src/aiplatform/development/review_requests.py
---
# Open review requests pinned to a diff

## Goal
Implement `ReviewRequests.create` and `ReviewRequests.get` in `src/aiplatform/development/review_requests.py` exactly as their docstrings say. Tests go in a new file `tests/aiplatform/test_review_create.py`. Phase 11, decision 235.

## Read
`src/aiplatform/development/review_requests.py` only (about 170 lines).

## Do
Fixture (verbatim):
```python
import sqlite3

import pytest

from aiplatform.task_store.store import migrate


@pytest.fixture
def conn() -> sqlite3.Connection:
    """An in-memory, migrated tasks.db in autocommit mode."""
    c = sqlite3.connect(":memory:", isolation_level=None)
    c.execute("PRAGMA foreign_keys = ON")
    migrate(c)
    return c
```
Use `A = "a" * 40`, `B = "b" * 40`, `C = "c" * 40`. Build rows with `get`'s `ReviewRequest` (map columns by name; forge columns are not in the dataclass). Ids are `RR-` + `secrets.token_hex(4).upper()`. Use `BEGIN IMMEDIATE` ... `COMMIT`, `ROLLBACK` on any exception.
Tests (about 9): id format `^RR-[0-9A-F]{8}$`; stored `diff_sha256 == diff_sha256(diff)` and status `open`; `get` of unknown id raises `KeyError`; neither owner, both owners, abbreviated commit (`"abc123"`), upper-case hex, equal commits, empty diff each raise `ReviewError` and write nothing; a second `create` for the same repo and work item supersedes the first (`open` and `approved` rows become `superseded`; set `approved` with a direct `UPDATE`); a `merged` or `closed` earlier row is not touched; another repo's or another work item's rows are not touched; finding-owned requests supersede by `finding_id` the same way.

## Edge cases (must be tested)
Commit with 39 or 41 hex digits; `G` in a commit; diff of one byte `b"\n"` is allowed.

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
