---
id: wl9-lead-web
kind: feature
risk: R2
priority: 12
steps: 80
minutes: 50
data_class: public
depends_on: [wl8-reply-links, wl16-rounds]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_web.py
  - tests/aiplatform/test_wl9_lead_web.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl9_lead_web.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/lead_web.py tests/aiplatform/test_wl9_lead_web.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_web.py tests/aiplatform/test_wl9_lead_web.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_web.py
  - pydoclint src/aiplatform/pipeline_engine/lead_web.py
---
# Chat: the web lookup tool

## Goal
In src/aiplatform/pipeline_engine/lead_web.py write the bodies of `LeadWeb.lookup`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Split it into small private methods.

## Tests
Create tests/aiplatform/test_wl9_lead_web.py. Use a real `WorkStore(sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None))` with a thread, a session and turns. Most tests use a fake in place of `Rounds` whose `run` records its arguments; the first one uses a real `Rounds` on fakes for `write`, `reader` and `call`.
- **What can leave**: a branch with an Owner message, a tool turn "NOTE-SECRET", an Atlas reply "REPLY-SECRET https://example.com/REPLY" and the Owner's question. None of it is anywhere in what `write`, `reader` or `call` received. The same when `_args` is `{"query": "ARG-SECRET"}`.
- A message on another branch of the thread, and one after `turn`, are not in `texts`.
- Links: only from the Owner's messages; the newest message that has any wins; `http://` and `https://localhost/` are left out.
- The exact result for a forecast, for answers with points, for `unread` and for nothing found. No address is in the result outside `for_owner`.
- `NothingToLookUp` is NOTHING; `DaemonRefused("limit")` has that code's own text; `DaemonRefused("new")`, `DaemonRefused()` and a RuntimeError are DOWN; `__cause__` is None each time.
- An unknown `turn` in `extra`: NOTHING and `run` was not called.

## Read only these
- `cat src/aiplatform/pipeline_engine/lead_web.py`
- `grep -n "    def " src/aiplatform/pipeline_engine/store.py`
- `sed -n '/    def path/,/    def leaf/p' src/aiplatform/pipeline_engine/store.py`
- `sed -n '/^class NothingToLookUp/,/^def _not_written/p' src/aiplatform/web_lookup/rounds.py`
- `grep -n "^def links_in" -A4 src/aiplatform/pipeline_engine/reply_links.py`
- `sed -n '/^class Identity/,$p' src/aiplatform/tool_server/identity.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
