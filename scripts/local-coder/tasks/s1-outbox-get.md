---
id: s1-outbox-get
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/send_path.py
  - tests/aiplatform/test_personal_outbox_get.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_outbox_get.py tests/aiplatform/test_personal_send_path.py
  - ruff check src/aiplatform/personal/send_path.py tests/aiplatform/test_personal_outbox_get.py
  - ruff format --check src/aiplatform/personal/send_path.py tests/aiplatform/test_personal_outbox_get.py
  - mypy src/aiplatform/personal/send_path.py
---
# Read a stored outbox copy

## Goal
`src/aiplatform/personal/send_path.py` (decision 241): implement `Outbox.get` exactly as its
docstring says, and test it in a new file `tests/aiplatform/test_personal_outbox_get.py`.

## How to work
- Read only: `grep -n "def \|^class\|^[A-Z_]* = " src/aiplatform/personal/send_path.py`, then
  `sed -n` the `Outbox` class and `mail_from_json`. Do not read the module docstring's callers,
  `gate.py` or other tests.
- Table: `outbox(draft_sha256 PK, mail_json, status, approval_id, message_id, error, kept_at,
  done_at)`. The connection's `row_factory` is `sqlite3.Row`.
- Body: `SELECT mail_json, status FROM outbox WHERE draft_sha256 = ?`; no row raises
  `KeyError(digest)`; else return `(mail_from_json(row["mail_json"]), row["status"])`.
- Delete the `_ = digest` line in `get` and the `# noqa: DOC502 ...` comment after its docstring.
  Keep `_not_written` (`finish` still uses it). Change nothing else: `test_personal_send_path.py`
  pins every other function's source and fails if you do.
- Fixture (verbatim):

```python
import sqlite3

import pytest

from aiplatform.personal.send_path import OutgoingMail, Outbox, draft_hash

MAIL = OutgoingMail(
    account="icloud", principal="owner", to=("pat@example.org",), subject="Hi", body="Hello."
)


@pytest.fixture
def outbox() -> Outbox:
    """An outbox over an in-memory database with a fixed clock."""
    return Outbox(sqlite3.connect(":memory:", isolation_level=None), lambda: 5.0)
```
- `outbox.keep(mail)` and `outbox.claim(digest, "ap_1")` are written: use them to seed rows.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 6):
1. `get(keep(MAIL))` returns `(MAIL, "kept")`.
2. After `claim(digest, "ap_1")`, the status is `"sending"`.
3. A hash never kept raises `KeyError`.
4. `get("")` raises `KeyError`.
5. A mail with `cc`, `bcc` and one attachment `("a.pdf", "1" * 64)` reads back equal (tuples).
6. `get("x' OR '1'='1")` raises `KeyError` while MAIL is kept.

## Do not
Change any other function, the schema, `test_personal_send_path.py`, or any signature.

## Done when
Every command under `checks` passes.
