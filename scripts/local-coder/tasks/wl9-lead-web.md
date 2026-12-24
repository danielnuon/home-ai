---
id: wl9-lead-web
kind: feature
risk: R2
priority: 12
steps: 80
minutes: 50
data_class: public
depends_on: [wl1-lookup-query, wl3-reading-ask]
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
Create tests/aiplatform/test_wl9_lead_web.py. Use a real `WorkStore(sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None))` with a thread, a session and turns; fakes for `write`, `reader` and `call` that record what they get.
- **What the writer sees**: a branch with an Owner message, a tool turn "NOTE-SECRET", an Atlas reply "REPLY-SECRET" and the Owner's question. Neither secret is anywhere in what `write`, `reader` or `call` received. The same when `_args` is `{"query": "ARG-SECRET"}`.
- A message on another branch of the thread, and one after `turn`, are not seen either.
- A search that works: the exact result; no address and no page text outside `for_owner`; `steering` adds the warning.
- A forecast that works, with the exact result.
- The writer answers badly once, then well: two calls. Badly twice, or `{"kind": "none"}`: WebToolError NOTHING, `call` never used.
- No pages: NO_RESULTS and the reader is not asked. A reader that answers badly twice: UNREAD with the addresses kept in `for_owner`.
- `{"ok": False, "error": "limit"}` gives that code's own text; an unknown code, an OSError, a ValueError, `{"ok": True}`, and a RuntimeError from `write` give DOWN with `__cause__` None.
- An unknown `turn` in `extra`: NOTHING.

## Read only these
- `cat src/aiplatform/pipeline_engine/lead_web.py`
- `grep -n "    def " src/aiplatform/pipeline_engine/store.py`
- `sed -n '/    def path/,/    def leaf/p' src/aiplatform/pipeline_engine/store.py`
- `grep -n "^def \|^class \|^    [a-z_]*:" src/aiplatform/web_lookup/query.py src/aiplatform/web_lookup/reading.py`
- `sed -n '/^class Identity/,$p' src/aiplatform/tool_server/identity.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
