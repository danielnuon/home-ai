---
id: cs3-steps-to-brain
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [cs2-step-words]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - src/control_center/backends/engine/chat.py
  - tests/control_center/test_cs3_steps_to_brain.py
checks:
  - python -m pytest -q tests/control_center/test_cs3_steps_to_brain.py tests/control_center/test_engine_chat.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py src/control_center/backends/engine/chat.py tests/control_center/test_cs3_steps_to_brain.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py src/control_center/backends/engine/chat.py tests/control_center/test_cs3_steps_to_brain.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py src/control_center/backends/engine/chat.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py src/control_center/backends/engine/chat.py
---
# Chat: send a reply's steps to Brain

## Goal
1. src/aiplatform/pipeline_engine/endpoints.py, `turn_view`: add the key `"steps"`: `[step_view(t) for t in self.store.steps(turn.id)]` when `turn.author == "lead"`, else `[]`. Import `step_view` from `aiplatform.pipeline_engine.steps`.
2. Same file, `_branch_on_show`: a reply that was stopped before its first word (author "lead", state "stopped", empty text) is no branch to go back to. Leave such turns out of `siblings`, unless it is the turn being shown.
3. src/control_center/backends/engine/chat.py, `_message`: pass `steps=[ChatStep(**step) for step in turn["steps"]]`. Import `ChatStep` from `control_center.contract.today`.

## Tests
Create tests/control_center/test_cs3_steps_to_brain.py. For the engine use `engine, chat, turns, wait_idle, UID` from `tests.aiplatform.test_front_door`; for Brain use `engine_client` and `settled` from `tests.control_center.test_engine_chat` (import the fixture by name with `# noqa: F401`).
- After a plain chat, add two tool turns under the reply by hand with `e.store.add_turn(session, reply_id, "tool", text, tool="work.status")` (`session = e.store.sessions(thread_id)[0]`): the reply's view has two steps in order, "Checked your chats", with the counts of the JSON put in; the Owner's message has `steps == []`.
- A tool turn under the Owner's message (how older chats stored them) shows on neither.
- In Brain, a reply's `steps` is a list, and an Owner message's is empty.
- `EngineLeadChat._message` with a view holding one step gives a ChatMessage whose `steps[0].doing` is that step's.
- A stopped empty reply beside a finished one: the finished one's `siblings` is [] and its `branch` is 1. A stopped reply with words still counts as a branch.

## Read only these
- `sed -n '/    def turn_view/,/    def _threads/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/    def _message/,/    # LeadChat/p' src/control_center/backends/engine/chat.py`
- `sed -n '/^def step_view/,$p' src/aiplatform/pipeline_engine/steps.py`
- `sed -n '/^UID/,/^def discord/p' tests/aiplatform/test_front_door.py`
- `sed -n 18,50p tests/control_center/test_engine_chat.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
