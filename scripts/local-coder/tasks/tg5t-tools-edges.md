---
id: tg5t-tools-edges
kind: tests
risk: R2
priority: 23
steps: 50
minutes: 35
data_class: public
depends_on: [tg5-tools-in-chat]
allowed_paths:
  - tests/aiplatform/test_tg5t_tools_in_chat_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg5t_tools_in_chat_edges.py tests/aiplatform/test_tg5_tools_in_chat.py
  - ruff check tests/aiplatform/test_tg5t_tools_in_chat_edges.py
  - ruff format --check tests/aiplatform/test_tg5t_tools_in_chat_edges.py
---
# Tests: what the calculator and the search of past chats may do in chat

## Goal
New file `tests/aiplatform/test_tg5t_tools_in_chat_edges.py`, with `build_standin` and the `Script` and `standin` of `tests/aiplatform/test_wl11_chat_lookup.py` (spec v2 §22.5). A model step is `ModelReply(tool="calc.run", args={"line": "1+1"})`, the last one `ModelReply("Done.")`.
- Foreman is offered `calc.run` and not `chats.search`; a call by Foreman to `chats.search` gives "there is no chats.search tool here".
- `9**9**9` gives a refusal in `tool_results`, and the turn still ends with a reply.
- After `chats.search`, a call to `work.propose_resolution` in the same turn is "there is no ... tool here"; a `calc.run` after it still works. The same when the search was refused for empty words.
- One finished chat with the word "zebrafish" is found from a second chat, and not from itself. After `engine.memory.unindex(<its id>)` it isn't found.
- In a temporary chat a call to `chats.search` is "there is no chats.search tool here".
- After a search for "zebrafish" and a sum with 64.50, `json.dumps` of the audit list's events holds neither.

If a test fails because the product does something else, don't change the test: say so in the last message and stop.

## Read only these
- `sed -n 50,115p tests/aiplatform/test_wl11_chat_lookup.py`
- `cat tests/aiplatform/test_tg5_tools_in_chat.py`
- `sed -n '/^class AuditList/,/^class /p' src/aiplatform/pipeline_engine/standin.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
