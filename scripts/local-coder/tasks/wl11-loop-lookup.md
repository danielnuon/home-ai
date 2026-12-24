---
id: wl11-loop-lookup
kind: feature
risk: R2
priority: 12
steps: 90
minutes: 60
data_class: public
depends_on: [wl8-reply-links, wl10-lookup-grant]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - tests/aiplatform/test_wl11_loop_lookup.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl11_loop_lookup.py tests/aiplatform/test_front_door.py tests/aiplatform/test_wl8_reply_links.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_wl11_loop_lookup.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_wl11_loop_lookup.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py
---
# Chat: sources under the reply, and no other links

## Goal
Connect lookups to the chat loop in src/aiplatform/pipeline_engine/lead_loop.py. Change only what is listed.
1. `_think` builds `who` with `turn=reply.parent_id or ""`.
2. After a `web.lookup` call, whatever its status: remove it from `offered` and from `prompt.tools`, so a second one in the same turn is "no such tool". Remove every tool that is not in `lead_web.AFTER_LOOKUP` from both as well: words from a page must not lead to an action. When its result is a dict with `lead_web.FOR_OWNER`, take that part out before the JSON for `prompt.tool_results` is made, and keep it for the footer. The stored tool turn keeps the whole result.
3. Every lead's words pass through `reply_links.without_links(text, allowed)`, both while they stream (`_partial`) and in the final answer. `allowed` is the union of `links_in(turn.text)` over the Owner's and the lead's turns on `store.path(thread, reply.parent_id)`, worked out once per turn. Tool turns don't count.
4. When a lookup gave a FOR_OWNER part and the final words are not empty, `reply_links.footer(searched, urls, ignored)` is added after them, and only after step 3. A stopped reply gets it too.
Keep `_think` and `_answer` within the lint limits with small private methods or one small dataclass for the turn.

## Tests
Create tests/aiplatform/test_wl11_loop_lookup.py, with `build_standin(StandInOptions(words=<scripted model>))` as tests/aiplatform/test_front_door.py does, and a made-up handler put in `engine.tools.handlers["web.lookup"]`.
- The model calls `web.lookup`, then answers: the reply ends with the footer; the second prompt's `tool_results` hold neither the address nor `for_owner`; the stored tool turn holds the address; the handler's identity has the Owner's turn id in `extra["turn"]`.
- A second `web.lookup` in the same turn is "no such tool" and the handler ran once; in the next turn it runs again.
- After a lookup in a turn, `work.propose_resolution` is "no such tool", its handler never ran and the thread is still open; `platform.status` still works; in the next turn `work.propose_resolution` is offered again. The same when the lookup failed.
- The model writes `https://evil.example/?d=note`: no stored text of the reply ever holds `https://evil`, neither in a listener's streamed turns nor at the end.
- An address the Owner typed is kept; so is a source from the reply before.
- A handler that raises ValueError("fixed words"): the turn ends with the model's answer and no footer.
- An empty final answer gets no footer.

## Read only these
- `sed -n '/    # The turn itself/,/    def _after/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n 14,34p src/aiplatform/pipeline_engine/lead_loop.py`
- `cat src/aiplatform/pipeline_engine/reply_links.py`
- `sed -n '/^TOOL = /,/^ABOUT/p' src/aiplatform/pipeline_engine/lead_web.py`
- `sed -n 185,235p tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
