---
id: sa2-send-after
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [sa1-later-box]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_loop.py
  - tests/aiplatform/test_sa2_send_after.py
checks:
  - python -m pytest -q tests/aiplatform/test_sa2_send_after.py tests/aiplatform/test_front_door.py tests/aiplatform/test_cs4_steps_as_they_run.py
  - ruff check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_sa2_send_after.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_loop.py tests/aiplatform/test_sa2_send_after.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_loop.py
  - pydoclint src/aiplatform/pipeline_engine/lead_loop.py
---
# Chat: send a saved message once the reply has ended

## Goal
In src/aiplatform/pipeline_engine/lead_loop.py, class `LeadLoop`:
1. `__init__`: `self.later = LaterBox(store.conn, store.lock, store.clock)`. Import `LaterBox` from `aiplatform.pipeline_engine.later`.
2. Add `def answering(self, thread_id: str) -> str | None`, next to `busy`: under `self._guard`, the `reply_id` of the thread's running reply, or None when there is none or its `cancel` is set. Docstring: "The reply being written in the thread, unless it has been stopped."
3. `_turn`: after the `with self._lock(...)` block, so outside the lock, call `self._send_next(reply)`.
4. Add `def _send_next(self, reply: Turn) -> None`: "Send the thread's oldest saved message, once a reply has ended by itself." Return without taking anything unless all hold: `self.store.turn(reply.id)` has state "done"; the thread exists and has no `resolved_at`; `self.busy(thread_id)` is False. Then `saved = self.later.take(thread_id)`; when there is one, `owner, _, _ = self.submit(TurnRequest(thread_id, saved.text))` and `self._emit(owner.id)`, so Brain hears about the Owner's message too.

## Tests
Create tests/aiplatform/test_sa2_send_after.py. Use the engine and a scripted model as tests/aiplatform/test_cs4_steps_as_they_run.py does; wait with a deadline, never a fixed sleep.
- One saved message, a reply ends: the message becomes an Owner turn under that reply, it is answered, and the box is empty.
- Two saved messages: the second is sent only after the first one's reply has ended.
- A reply stopped with `halt` sends nothing; the message still waits.
- A thread that was resolved by the reply (`work.propose_resolution`) sends nothing.
- A saved message in one thread isn't sent when a reply in another thread ends.
- A listener gets the Owner's turn that was sent.
- `answering` is the reply's id while the model writes (hold the model on an Event), None after `halt`, and None when idle.
- When the model raises an unexpected RuntimeError, nothing is sent.

## Read only these
- `sed -n '/    def __init__(self, store/,/    # The front ends/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/    def halt/,/    def sweep/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/    # The turn itself/,/    def _lock/p' src/aiplatform/pipeline_engine/lead_loop.py`
- `sed -n '/^class LaterBox/,$p' src/aiplatform/pipeline_engine/later.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
