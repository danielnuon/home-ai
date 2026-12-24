---
id: wl1-lookup-query
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/web_lookup/query.py
  - tests/aiplatform/test_wl1_query.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl1_query.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/query.py tests/aiplatform/test_wl1_query.py
  - ruff format --check src/aiplatform/web_lookup/query.py tests/aiplatform/test_wl1_query.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/query.py
  - pydoclint src/aiplatform/web_lookup/query.py
---
# Web lookup: write and check the search words

## Goal
In src/aiplatform/web_lookup/query.py write the bodies of `messages` and `parse`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Private helpers may be added.

## Tests
Create tests/aiplatform/test_wl1_query.py.
- `messages`: four texts give the last three, oldest first, inside marked lines; a 3,000-character text is cut to 2,000; blank texts are left out; a text that holds the nonce loses it, also when removing it once would join a new copy (`"abab" + "cdcd"` halves: with nonce `abcd`, the text `ababcdcd` must not leave `abcd` behind, so remove until none is left); only blank texts raise QueryError "nothing to look up"; with `tried=("tide times",)` the user message ends with the two lines of the docstring, and without it nothing of them is there.
- `parse`: each of the four forms, alone, in a fence and in a ```json fence; every value of `WHEN`.
- `parse` refuses: a missing or extra key, also an extra key beside `{"kind": "page"}`; an unknown kind; `when` "hour" and null; `near_home` 1 and "true"; `days` 0, 8, true, 1.0 and "1"; a query that is empty, only blank space, 121 characters, or holds a zero-width space, "://" or "@"; a newline inside a query becomes one space; two objects; a list; NaN; 1,001 characters; deep nesting (`"[" * 900`) raises QueryError and not RecursionError.
- Every refusal has the text "the lookup could not be read", `__cause__` None and `__suppress_context__` True.
- Hypothesis (max_examples=200): for any text, `parse` returns a Lookup or None or raises QueryError, and a returned query is printable and 1 to 120 characters long when `kind` is "search".

## Read only these
- `cat src/aiplatform/web_lookup/query.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
