---
id: ad5a-outside-mark
kind: feature
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad2-build-tool]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/lead_loop.py
  - tests/aiplatform/test_ad5a_outside_mark.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad5a_outside_mark.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_ad5a_outside_mark.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_ad5a_outside_mark.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py
---
# Atlas: know when a chat has read outside text

## Goal
1. src/aiplatform/pipeline_engine/tools.py: add `OUTSIDE_TOOLS = frozenset({"web.lookup", "web.research", "browser.task", "mail.read", "mail.search"})` under LEAD_TOOLS with the docstring "Tools whose results come from outside; what they return must never start build work." If it is already there, leave it.
2. src/aiplatform/pipeline_engine/lead_loop.py, in `_think`: before each `self._tool(...)` set `who.extra["reply"] = reply.id` and `who.extra["outside"]`: "turn" when a tool in `prompt.tool_results` is in OUTSIDE_TOOLS; else "chat" when `self._read_outside(thread)`; else "".
3. The new private method `_read_outside(self, thread) -> bool` is True when any turn of the thread, on any branch, has a `tool` in OUTSIDE_TOOLS, or any turn of the threads it was branched from (`parent_thread`, each followed once).

## Tests
Create tests/aiplatform/test_ad5a_outside_mark.py:
Use a scripted model, and register made-up handlers that record `who.extra` for "web.research" and "work.status" (add "web.research" to the offered tools in the test).
- An outside tool and then work.status in one answer: the second call sees "turn", the first sees "".
- work.status in the next answer of that chat sees "chat"; so it does in a chat branched from it, and after the outside answer was regenerated.
- Another chat sees "".
- `reply` is the id of the reply being written.
- Two chats that name each other as parent end without a loop.

## Read only these
- `sed -n 1,45p src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/    def _think/,/    def _partial/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n 1,160p tests/aiplatform/test_front_door.py`
- `sed -n '/    def turns/,/^    def /p' src/aiplatform/pipeline_engine/store.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This keeps outside text away from build work: an independent reviewer reads every line.

## Done when
All checks pass.
