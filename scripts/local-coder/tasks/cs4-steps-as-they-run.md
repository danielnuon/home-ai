---
id: cs4-steps-as-they-run
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [ad5a-outside-mark]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - tests/aiplatform/test_cs4_steps_as_they_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_cs4_steps_as_they_run.py tests/aiplatform/test_front_door.py tests/aiplatform/test_wl11_loop_lookup.py tests/aiplatform/test_ad5a_outside_mark.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_cs4_steps_as_they_run.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_cs4_steps_as_they_run.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py
---
# Chat: show a tool call while it runs

## Goal
In src/aiplatform/pipeline_engine/lead_loop.py:
1. `_think`: today the tool turn is stored after the call, under the Owner's message. Store it before the call instead, under the reply, and finish it afterwards:
   - before the call, `step = self.store.add_turn(session, reply.id, "tool", "", tool=answer.tool, state="streaming")`, then `self._emit(reply.id)`;
   - after the call, `self.store.update_turn(step.id, text, "done" if result.get("status") == "ok" else "stopped")` with the same `text` that is stored today, then `self._emit(reply.id)`.
   - if the call raises, finish the step as "stopped" with empty text and let the exception go on.
   Put this in one private method if `_think` would pass the lint limits. Nothing else about the call, its identity, its result or the prompt changes.
2. `_prompt`: leave out of `branch` a lead turn whose text is empty, so a reply stopped before its first word isn't handed to the model as an empty answer.

## Tests
Create tests/aiplatform/test_cs4_steps_as_they_run.py, with a scripted model as `test_two_concurrent_threads_to_one_lead_stay_isolated` in tests/aiplatform/test_front_door.py does, and handlers put in `engine.tools.handlers[...]`.
- One call to `work.status`, then an answer: `store.steps(reply.id)` is one turn, state "done", with the result as text; no tool turn has the Owner's message as its parent.
- While the handler runs, `store.steps(reply.id)` holds that call with state "streaming" and empty text (look from inside the handler).
- A listener is told about the reply once before the handler runs and once after it, before any word of the answer.
- A tool that isn't offered ends as "stopped"; so does one whose handler raises ValueError.
- Two calls in one turn give two steps in order.
- Regenerating gives the new reply its own steps; the first reply keeps its own.
- A reply stopped before its first word isn't in the next prompt's `recent_turns`; one stopped after some words is.
- `engine.store.recover()` turns a step left "streaming" into "stopped".

## Read only these
- `sed -n '/    def _prompt/,/    def _partial/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/    def add_turn/,/    def turn(/p' src/aiplatform/pipeline_engine/store.py`
- `sed -n '/^def test_two_concurrent/,/^def test_messages_to_a_busy/p' tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
