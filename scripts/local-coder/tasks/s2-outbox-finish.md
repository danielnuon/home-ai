---
id: s2-outbox-finish
kind: fix
priority: 41
depends_on: [s1-outbox-get]
allowed_paths:
  - src/aiplatform/personal/send_path.py
  - tests/aiplatform/test_personal_outbox_finish.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_outbox_finish.py tests/aiplatform/test_personal_outbox_get.py tests/aiplatform/test_personal_send_path.py
  - ruff check src/aiplatform/personal/send_path.py tests/aiplatform/test_personal_outbox_finish.py
  - ruff format --check src/aiplatform/personal/send_path.py tests/aiplatform/test_personal_outbox_finish.py
  - mypy src/aiplatform/personal/send_path.py
---
# Record how a send ended

## Goal
`src/aiplatform/personal/send_path.py` (decision 241): implement `Outbox.finish` exactly as its
docstring says, and test it in a new file `tests/aiplatform/test_personal_outbox_finish.py`.

## How to work
- Read only: `grep -n "def \|^class\|^[A-Z_]* = " src/aiplatform/personal/send_path.py`, then
  `sed -n` the `Outbox` class and `_not_written`. Do not read `gate.py` or other tests.
- Table: `outbox(draft_sha256 PK, mail_json, status, approval_id, message_id, error, kept_at,
  done_at)`; statuses `kept`, `sending`, `sent`, `failed`. `row_factory` is `sqlite3.Row`.
- Body:
  - `status` not in `("sent", "failed")` raises `SendError` before any query.
  - `UPDATE outbox SET status = ?, message_id = ?, error = ?, done_at = ? WHERE draft_sha256 = ?
    AND status = 'sending' AND approval_id = ?` with `error or None` and `self.clock()`.
  - `cursor.rowcount != 1` raises `SendError("that copy is not being sent under this approval")`.
- Delete the `_ = (...)` line in `finish`, the `# noqa: DOC502 ...` comment after its docstring,
  AND the whole `_not_written` function plus `NoReturn` from the `typing` import (nothing else
  uses them now). Change nothing else: `test_personal_send_path.py` pins every other function.
- Fixture (verbatim):

```python
import sqlite3

import pytest

from aiplatform.personal.send_path import OutgoingMail, Outbox, SendError

MAIL = OutgoingMail(
    account="icloud", principal="owner", to=("pat@example.org",), subject="Hi", body="Hello."
)


@pytest.fixture
def outbox() -> Outbox:
    """An outbox over an in-memory database whose clock reads 7.0."""
    return Outbox(sqlite3.connect(":memory:", isolation_level=None), lambda: 7.0)


def row(outbox: Outbox) -> sqlite3.Row:
    """The single outbox row."""
    return outbox.conn.execute("SELECT * FROM outbox").fetchone()
```
- Seed with `digest = outbox.keep(MAIL)` and `outbox.claim(digest, "ap_1")` (both written).
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. `finish(digest, "sent", approval_id="ap_1", message_id="m-1", error="")` sets status `sent`,
   `message_id` `"m-1"`, `error` None, `done_at` 7.0.
2. `"failed"` with `message_id=None, error="boom"` stores `error` `"boom"`.
3. A second `finish` after `sent` raises `SendError` and leaves the row unchanged.
4. A `kept` copy that was never claimed raises `SendError` and stays `kept`.
5. A different `approval_id` (`"ap_2"`) raises `SendError` and the row stays `sending`.
6. `status="kept"` and `status="sending"` raise `SendError` (parametrize) and the row stays.
7. An unknown hash raises `SendError`.
8. `approval_id="ap_1' OR '1'='1"` raises `SendError` and the row stays `sending`.

## Do not
Change any other function, the schema, `test_personal_send_path.py`, or any signature.

## Done when
Every command under `checks` passes.
