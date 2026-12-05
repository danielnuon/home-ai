---
id: c4a-routing-rules
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/rules.py
  - tests/aiplatform/test_personal_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_rules.py
  - ruff check src/aiplatform/personal/rules.py tests/aiplatform/test_personal_rules.py
  - ruff format --check src/aiplatform/personal/rules.py tests/aiplatform/test_personal_rules.py
  - mypy src/aiplatform/personal/rules.py
  - pydoclint src/aiplatform/personal/rules.py
---
# Implement Owner corrections as routing rules

## Goal
`src/aiplatform/personal/rules.py` has the interface (docstrings and signatures) but every
function raises `NotImplementedError`. Implement the four functions and write their tests
(spec 20.12: a correction becomes a deterministic rule, so the model is not trusted twice).

## How to work
- Read only `src/aiplatform/personal/rules.py`, `sed -n 84,200p src/aiplatform/personal/store.py`
  and `sed -n 93,101p src/aiplatform/personal/schema.py` (the `rules` table: id, kind,
  match_json, result_json, source, created, confirmed). Do not read other files.
- Keep every signature and docstring; add a `Raises:` section where a function raises.
- Write the module first, then the tests in two parts, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
1. `sender_key(sender)`: if the text holds `<` and a later `>`, take what is between the last
   `<` and the `>` after it; strip spaces; lower-case. `"Ann <Ann@X.org>"` gives `"ann@x.org"`,
   `" BOB@y.com "` gives `"bob@y.com"`.
2. `add_correction(records, kind, match, result, now)`:
   - `kind` must be `"routing"` or `"categorization"`, else `ValueError`.
   - `match` must have exactly one key, `"sender"` or `"sender_domain"`, with a non-empty value,
     else `ValueError`. Store the value lower-cased.
   - For `routing`, `result` keys must be a non-empty subset of `{"principal", "domain"}`; for
     `categorization`, exactly `{"category"}`; values non-empty strings; else `ValueError`.
   - Encode with `json.dumps(..., sort_keys=True)`.
   - If a rule with the same kind and the same encoded match exists, update it: its result
     becomes the old result with the new keys laid over it, and `confirmed` goes back to 0.
     Return its id. Otherwise insert a row with `source="owner_correction"`, `confirmed=0`,
     `created=now`. Use `records.insert` / `records.update` with `actor="owner"` so history
     is kept. Find an existing rule with
     `records.conn.execute("SELECT id, result_json FROM rules WHERE kind = ? AND match_json = ?", ...)`.
3. `route_for(records, sender)`: key = `sender_key(sender)`, domain = the text after the last
   `@` (empty if none). Read all rules ordered by `created, id`. A rule applies when its match
   is `{"sender": key}` or `{"sender_domain": domain}`. For each of `principal`, `domain`,
   `category`: a value from a `sender` rule beats one from a `sender_domain` rule; among rules
   of the same specificity, the later one wins. Return a `Route`.
4. `correct_case(records, case_id, sender, now, *, principal=None, domain=None)`: `ValueError`
   when both are None. Update the case with the given fields only, `actor="owner"`; then return
   `add_correction(records, "routing", {"sender": sender_key(sender)}, <same fields>, now)`.

Tests in `tests/aiplatform/test_personal_rules.py` (one-line module docstring naming spec 20.12,
plain functions with `-> None` and one-line docstrings). Use this fixture verbatim:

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

## Do not
Change any other file or the public names. No third-party imports.

## Done when
Every command under `checks` passes.
