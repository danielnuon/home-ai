---
id: c4b-routing-rules-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_personal_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_rules.py
  - ruff check tests/aiplatform/test_personal_rules.py
  - ruff format --check tests/aiplatform/test_personal_rules.py
---
# Test Owner corrections as routing rules

## Goal
`src/aiplatform/personal/rules.py` turns Owner corrections into routing rules (spec 20.12).
It is implemented; write its tests. Do not change the module.

## How to work
- Read only `src/aiplatform/personal/rules.py`. Do not read other files.
- Write the tests in two parts, running pytest after each. Keep each test short.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Create `tests/aiplatform/test_personal_rules.py` (one-line module docstring naming spec 20.12,
plain functions with `-> None` and one-line docstrings). Read a rule row with
`records.get("rules", rule_id)` and decode `match_json` / `result_json` with `json.loads`.
Start from this fixture, verbatim:

```python
import sqlite3

import pytest

from aiplatform.personal import store

NOW = "2026-12-05T08:00:00Z"
LATER = "2026-12-06T08:00:00Z"


@pytest.fixture
def records() -> store.Records:
    """A store with principals owner and mom, and one email case c1 for owner."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    store.migrate(conn)
    recs = store.Records(conn)
    recs.insert(
        "principals", {"id": "owner", "display_name": "Me", "relationship": "self"}, actor="t"
    )
    recs.insert(
        "principals", {"id": "mom", "display_name": "Mom", "relationship": "parent"}, actor="t"
    )
    recs.insert(
        "cases",
        {
            "id": "c1",
            "domain": "calendar",
            "principal": "owner",
            "title": "Bill",
            "source": "email",
            "created": NOW,
            "updated": NOW,
        },
        actor="t",
    )
    return recs
```

Cover: both `sender_key` examples plus a sender with no angle brackets; each `ValueError` case
of `add_correction` (bad kind, two match keys, empty value, routing with `category`,
categorization with `principal`, empty result); insert sets source, confirmed 0 and created;
a second correction with the same match updates the same row (same id, merged result,
confirmed reset to 0 after you set it to 1 with `records.update`); `route_for` with no rules
gives `Route()`; a sender rule beats a domain rule for the same field while the domain rule
still fills a field the sender rule leaves out; the later of two domain rules wins;
`route_for("Ann <ANN@x.org>")` matches a rule stored for `ann@x.org`; `correct_case` changes
only the named field, keeps a history row with actor `owner`, and returns a rule whose
`route_for` gives the new principal; `correct_case` with neither field raises.
Also: a `sender_domain` rule never matches a sender with no `@`; `route_for` on
`"Bob <bob@x.org>"` uses a domain rule stored for `x.org`; two corrections with the same
`now` but different senders make two rules with different ids.

## Do not
Change any other file. No third-party imports beyond pytest.

## Done when
Every command under `checks` passes.
