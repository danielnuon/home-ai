---
id: c5a-brief-collect
kind: boilerplate
allowed_paths:
  - src/aiplatform/personal/brief.py
  - tests/aiplatform/test_personal_brief.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_brief.py
  - ruff check src/aiplatform/personal/brief.py tests/aiplatform/test_personal_brief.py
  - ruff format --check src/aiplatform/personal/brief.py tests/aiplatform/test_personal_brief.py
  - mypy src/aiplatform/personal/brief.py
  - pydoclint src/aiplatform/personal/brief.py
---
# Implement the daily brief's collect step

## Goal
`src/aiplatform/personal/brief.py` defines the brief's data classes and `collect`, which raises
`NotImplementedError`. Implement `collect` (spec 20.13) and write its tests. Keep every data
class, constant and docstring as it is.

## How to work
- Read only `src/aiplatform/personal/brief.py`, `sed -n 34,70p src/aiplatform/personal/schema.py`
  (principals, cases, obligations) and `grep -n "class Event" -A10 src/aiplatform/personal/bridge.py`.
  Do not read other files.
- Read rows with `records.conn.execute(...)`; rows are `sqlite3.Row` (index by name).
- Use small private helpers so no function has more than 10 branches.
- Write the module first, then the tests in two parts, running pytest after each.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`, and read what is
  left with `ruff check --output-format concise`.

## Do
Implement `collect(records, inputs)` with these rules. `today = inputs.today`; compare dates as
the first 10 characters of a stored value against `date.isoformat()` strings.

1. Principals: all rows of `principals`, the one with relationship `self` first, the rest by
   `display_name`. The `self` principal's id is the default owner of unmapped calendars.
2. Open cases are those whose status is not in `CLOSED`.
3. `due_cases`: open cases whose domain is not `BILL_DOMAIN` and whose `due` is set and on or
   before today. `Item(title, due, id, domain)`.
4. `bills`: open cases in `BILL_DOMAIN` whose `due` is set and on or before
   today + `LOOKAHEAD_DAYS`. Same Item shape.
5. `obligations`: obligations whose `next_due` is set and on or before today +
   `LOOKAHEAD_DAYS` (overdue ones included). `Item(title, next_due, id, domain)`.
6. `nudges`: cases with status `waiting_on_owner` whose `updated` date is on or before
   today - `NUDGE_DAYS`. `Item(title, updated, id, domain)`.
7. `agenda`: events from `inputs.events` whose `start` date is today. The principal is
   `inputs.calendar_principal.get(event.calendar_id)` or the `self` principal; skip the event
   when neither exists. `Item(event.title, event.start, event.id)`.
8. Every tuple is sorted by `(when or "", title)`.
9. Away mode (`inputs.away`): agenda, obligations and nudges stay empty, and the brief's
   `threads` and `held` are empty; `due_cases`, `bills` and `approvals` stay.
10. `groups` holds one `Group` per principal in the order of rule 1, leaving out groups where
    `empty()` is true. `Brief.date` is `today.isoformat()`. `approvals`, `threads` and `held`
    come from `inputs` (subject to rule 9), each sorted as in rule 8.

Tests in `tests/aiplatform/test_personal_brief.py` (one-line module docstring naming spec
20.13, plain functions with `-> None`, one-line docstrings). Use a fixture that builds an
in-memory store (`sqlite3.connect(":memory:")`, `row_factory = sqlite3.Row`,
`PRAGMA foreign_keys = ON`, `store.migrate`, `store.Records`) with principals `owner` (self,
"Me") and `mom` (parent, "Mom"), and insert rows with `records.insert(..., actor="t")`; cases
need `source`, `created` and `updated`; obligations need `rule` (use `"FREQ=YEARLY"`).
Use `TODAY = datetime.date(2026, 12, 5)`.

Cover each rule with its edges: a case due today is in, due tomorrow is out (non-bill); a bill
due on day 7 is in, day 8 is out; done and cancelled cases never appear; an overdue obligation
is in, one due on day 8 is out, one with no next_due is out; a nudge updated exactly 3 days
ago is in, 2 days ago is out, and an `open` case updated long ago is not a nudge; an event
today on a calendar mapped to mom lands in Mom's group, an unmapped one in Me's, an event
tomorrow is out; with no self principal an unmapped event is skipped; ordering of groups
(self first even when its name sorts later; add a parent "Aunt") and of items; empty groups
left out; away mode; a store with nothing in it gives `Brief("2026-12-05", False, ())`.

## Do not
Change any other file, the data classes or the constants. No third-party imports.

## Done when
Every command under `checks` passes.
