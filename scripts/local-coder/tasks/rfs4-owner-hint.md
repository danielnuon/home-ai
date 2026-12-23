---
id: rfs4-owner-hint
kind: feature
risk: R1
priority: 64
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/inference/owner_hint.py
  - src/aiplatform/pipeline_engine/engine_model.py
  - tests/aiplatform/test_rfs4_owner_hint.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfs4_owner_hint.py
  - ruff check src/aiplatform/inference/owner_hint.py src/aiplatform/pipeline_engine/engine_model.py tests/aiplatform/test_rfs4_owner_hint.py
  - ruff format --check src/aiplatform/inference/owner_hint.py src/aiplatform/pipeline_engine/engine_model.py tests/aiplatform/test_rfs4_owner_hint.py
  - mypy --follow-imports=silent src/aiplatform/inference/owner_hint.py src/aiplatform/pipeline_engine/engine_model.py
  - pydoclint src/aiplatform/inference/owner_hint.py src/aiplatform/pipeline_engine/engine_model.py
---
# Difficulty router: hear the Owner's hint in chat

## Goal
The router already gives a harder tier to a call whose `Signals.owner_hint` is set, but the chat never sets it.
1. Create src/aiplatform/inference/owner_hint.py with `owner_hint(text: str) -> bool`. True when the Owner's message starts with `/deep` followed by the end or blank space, or holds "think hard", "think harder" or "use the best model" as whole words, in any case and with any blank space between the words. False when "don't", "do not", "no need to" or "never" (also with a curly apostrophe) comes directly before the phrase. Text inside a fenced code block, or on a line that starts with ">", does not count: that is quoted and not an instruction.
2. In src/aiplatform/pipeline_engine/engine_model.py, `EngineModel.reply` passes `signals=Signals(owner_hint=owner_hint(text), step_id=step)` in its `Request`. `text` is `prompt.last_owner_text()`, and `step` is `f"{prompt.session_id}:{digest}"` where `digest` is the first 16 hex characters of the SHA-256 of the number of owner turns in `recent_turns`, a newline and `text`. Tool steps of one turn then share a step, and the next message starts at the normal tier.
The hint is read only from `last_owner_text()`, never from tool results, the summary or a model's words. Change nothing else: with no strong model loaded the router already falls back to longer thinking on the resident model.

## Tests
Create tests/aiplatform/test_rfs4_owner_hint.py:
- A table of texts for `owner_hint`: each phrase, upper case, a line break inside a phrase, `/deep`, `/deeper` (False), "/deep" in the middle (False), "rethink hardware" (False), the four negations, a fenced block, a quoted line, "".
- With a recording fake router: a plain message has `owner_hint` False and a step id; "think hard about this" has True.
- The phrase in a tool result, in the summary and in a lead's turn gives False.
- Two calls for one owner message share the step id; another message changes it.

## Read only these
- `sed -n '/^class EngineModel/,$p' src/aiplatform/pipeline_engine/engine_model.py`
- `sed -n '/^class Prompt/,/^class ModelReply/p' src/aiplatform/pipeline_engine/model.py`
- `sed -n '/^class Signals/,/^class Request/p' src/aiplatform/inference/router.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
