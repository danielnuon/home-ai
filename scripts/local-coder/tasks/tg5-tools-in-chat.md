---
id: tg5-tools-in-chat
kind: feature
risk: R2
priority: 23
steps: 60
minutes: 40
data_class: public
depends_on: [tg1-calc, tg2-chat-search, tg4b-note-in-loop, ad5a-outside-mark]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/steps.py
  - src/aiplatform/pipeline_engine/lead_loop.py
  - src/aiplatform/pipeline_engine/standin.py
  - tests/aiplatform/test_tg5_tools_in_chat.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg5_tools_in_chat.py tests/aiplatform/test_front_door.py tests/aiplatform/test_cn2_chat_notes.py tests/aiplatform/test_wl11_chat_lookup.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/steps.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_tg5_tools_in_chat.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/steps.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_tg5_tools_in_chat.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/steps.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/steps.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/standin.py
---
# Offer the calculator and the search of past chats in chat

## Goal
Spec v2 §22.5. The grants, the policy and `AFTER_LOOKUP` already name both tools.
1. tools.py: add `"calc.run"` and `"chats.search"` to LEAD_TOOLS, `"chats.search"` to OUTSIDE_TOOLS, and to TOOL_SCHEMAS:
   - `calc.run`, argument `line` ("One line, such as 0.18 * 64.50 or days(\"2026-12-31\", \"2027-04-15\")."): "Work out a sum or a date exactly. Use it for every calculation, also an easy one. It knows + - * / // % **, round, abs, min, max, sqrt, days(from, to), add_days(date, n) and weekday(date). Write 15% of 80 as 0.15 * 80."
   - `chats.search`, argument `words` ("One to three words to look for."): "Find what you and the Owner said in earlier chats. Use it when they refer to something from before that isn't in this chat."
   `PlatformTools.register` adds `"calc.run"`: it returns `{"result": work_out(str(args.get("line", "")))}`.
2. steps.py, WORDS: `"calc.run": ("Working it out", "Worked it out")` and `"chats.search": ("Searching your past chats", "Searched your past chats")`.
3. standin.py, `assemble`: after `memory` is made, `tools.handlers.update(LeadChats(memory.ops()["history.search"]).handlers())`.
4. lead_loop.py, `_think`: where the tools are cut to AFTER_LOOKUP after TOOL, do the same after an offered `"chats.search"`, whatever it returned. In a temporary chat (`thread["temporary"]`) `chats.search` is never offered: Brain says there that no memory is read.

## Tests (`tests/aiplatform/test_tg5_tools_in_chat.py`)
With `build_standin` and a scripted model:
- Atlas is offered both; Foreman gets `calc.run` and not `chats.search`, and a call by Foreman is "no such tool".
- `calc.run` with `0.18 * 64.50` puts `11.61` in the next prompt; `9**9**9` gives a refusal, and the turn still ends with a reply.
- After `chats.search`, `work.propose_resolution` in the same turn is "no such tool"; `calc.run` still works.
- A made-up chat about "zebrafish" is found from another chat, and not after it is deleted from the index.
- In a temporary chat Atlas is offered `calc.run` and not `chats.search`, and a call to it is "no such tool".
- The audit events hold neither "zebrafish" nor "64.50".
- Every tool in LEAD_TOOLS has an entry in `steps.WORDS`.

## Read only these
- `sed -n 20,120p src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^WORDS/,/^OTHER/p' src/aiplatform/pipeline_engine/steps.py`
- `sed -n '/    def _think/,/    def _tool(/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^def assemble/,/^def build_standin/p' src/aiplatform/pipeline_engine/standin.py`
- `cat src/aiplatform/pipeline_engine/lead_chats.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins. Change an existing file with a short python3 script that replaces the few lines named here, never by writing it again. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
