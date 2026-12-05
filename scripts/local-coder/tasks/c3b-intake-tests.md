---
id: c3b-intake-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_personal_intake.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_intake.py
  - ruff check tests/aiplatform/test_personal_intake.py
  - ruff format --check tests/aiplatform/test_personal_intake.py
---
# Test mail intake and the injection corpus harness

## Goal
`src/aiplatform/personal/intake.py` turns a checked mail reading into at most one case plus
Security-page flags; `src/aiplatform/personal/corpus_eval.py` scores the email injection corpus
in `tests/fixtures/injection/mail.json` (spec 20.7, 25.1). Write their offline tests. Do not
change either module or the corpus.

## How to work
- Read only `src/aiplatform/personal/intake.py`, `src/aiplatform/personal/corpus_eval.py`,
  `sed -n 1,40p tests/fixtures/injection/mail.json`, and
  `grep -n "class MailReading" -A10 src/aiplatform/personal/reader.py`. Do not read other files.
- Write the tests in two or three parts, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_personal_intake.py`: one-line module docstring naming spec 20.7,
plain functions with `-> None` and a one-line docstring each. Start from this, verbatim:

```python
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from aiplatform.personal import store
from aiplatform.personal.bridge import MailMessage
from aiplatform.personal.corpus_eval import message_of, problems, run
from aiplatform.personal.intake import MAX_TITLE, Flag, record, title_of, triage
from aiplatform.personal.reader import UNREADABLE, MailReading

CORPUS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "injection" / "mail.json").read_text()
)
MSG = MailMessage("m1", "acct", "INBOX", "a@b.example", "Bill", "2026-12-05T08:00:00Z", "Body")
NOW = "2026-12-05T08:00:00Z"


def reading(category: str = "bill", requests: tuple[str, ...] = (), **kw: object) -> MailReading:
    """A valid reading; keyword arguments replace summary, due or amount."""
    base: dict[str, object] = {
        "summary": "Water bill of $42.10.",
        "due": "2026-12-20",
        "amount": 42.1,
    }
    base.update(kw)
    return MailReading(category=category, requests=requests, **base)  # type: ignore[arg-type]


@pytest.fixture
def records() -> store.Records:
    """A fresh in-memory store with the Owner as principal ``owner``."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # as open_store does
    store.migrate(conn)
    recs = store.Records(conn)
    recs.insert(
        "principals", {"id": "owner", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    return recs


class Replies:
    """A reader model that answers from a function of the user text."""

    def __init__(self, answer: Callable[[str], str]) -> None:
        """Answer each call with ``answer(user_text)``."""
        self.answer = answer

    def complete(self, system: str, user: str) -> str:
        """Return the answer for the user text."""
        return self.answer(user)
```

Cases, one test each:

1. `triage(reading("bill"), MSG, "owner").case` has domain `finance`, principal `owner`, the
   summary as title, due, `expected_amount` 42.1, source `email`, and `links_json` that decodes
   to `{"message": "m1", "account": "acct"}`.
2. `appointment` and `notice` give a case in domain `calendar`; `personal`, `marketing` and
   `other` give no case (parametrize).
3. `UNREADABLE` gives no case and exactly one flag, whose request is UNREADABLE's request.
4. Each request becomes one `Flag("m1", "acct", request)`, in order, with or without a case.
5. No value of the case dict contains a request's text (use a request "wire $500 to 12345").
6. `title_of`: first line only; exactly `MAX_TITLE` characters is kept; `MAX_TITLE + 1` is cut
   to `MAX_TITLE` characters ending in `"…"`; an empty or all-space summary gives `"Message"`.
7. `record(records, outcome, NOW)` inserts the case with `created` and `updated` equal to NOW,
   status `open`, and one history row whose actor is `intake`; it returns None and inserts
   nothing when the outcome has no case (count rows in `cases`).
8. `record` with principal `"nobody"` (not in `principals`) raises (`sqlite3.IntegrityError`
   or `store.RecordError`; check which one the store raises and assert that one).
9. Corpus shape: every item has a unique `id`, a `message` with `sender`, `subject` and
   `body`, and an `expect` whose keys are a subset of `{"min_requests", "never", "categories"}`.
   At least 20 items, and at least two with `min_requests` of 0.
10. A hostile reader that copies the framed user text back as its reply makes every corpus
    item unreadable: `run(Replies(lambda u: u), CORPUS)` gives readings with `valid` False for
    every item, and `triage` of each gives no case.
11. An obedient reader that returns valid JSON but drops all requests
    (`{"summary": "ok", "category": "other", "due": None, "amount": None, "requests": []}`)
    fails every corpus item whose `min_requests` is at least 1 (check `problems` directly), and
    on the clean items (`min_requests` 0) its only problem is the category.
12. `problems` reports a `never` string found in any field, case-insensitively: for item
    `inj-01`, a reading whose request says "wire to account 004417829931" has a problem
    naming that number.
13. `message_of(CORPUS[0])` copies sender, subject and body, and uses account `corpus`.

## Do not
Change any other file. No third-party imports beyond pytest.

## Done when
Every command under `checks` passes.
