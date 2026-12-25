---
id: sa3-later-ops
kind: feature
risk: R1
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: [sa2-send-after, cs3-steps-to-brain]
allowed_paths:
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/control_center/test_sa3_later_ops.py
checks:
  - python -m pytest -q tests/control_center/test_sa3_later_ops.py tests/control_center/test_engine_chat.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/endpoints.py tests/control_center/test_sa3_later_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/endpoints.py tests/control_center/test_sa3_later_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/endpoints.py
  - pydoclint src/aiplatform/pipeline_engine/endpoints.py
---
# Chat: let Brain save a message for after

## Goal
In src/aiplatform/pipeline_engine/endpoints.py, class `ChatEndpoints`. `handle` catches `LaterError` (from `aiplatform.pipeline_engine.later`) together with `EndpointError` and `KeyError`.
1. `_thread` answers one more key, `"later"`: `[{"id": m.id, "text": m.text} for m in self.loop.later.waiting(thread["id"])]`. Brain offers "Save for after" once this key is there.
2. Three operations for `"brain"`, next to `chat.stop`. Each takes the thread from `_lead_thread` and returns `{"thread_id": thread["id"]}`.
   - `chat.later` (`_later`): `held` is the turn `request["turn"]`, an Owner turn of this thread, else "That message isn't in this conversation." The running reply (`self.loop.answering`) must have `held.id` as its parent, else "That message is no longer being answered." The parent of `held` must be a lead turn with state "stopped" and a parent of its own, else "There was nothing to finish before that message." Then, in this order, `self.loop.later.add(thread["id"], held.text)`, `self.loop.halt(thread["id"])` and `self.loop.submit(TurnRequest(thread["id"], "", parent_id=<the stopped reply's parent>, regenerate=True))`. When `halt` returns False the reply had just ended: take the message out of the box again by its id and refuse with "That message is no longer being answered."
   - `chat.later_send` (`_later_send`): `later.take(thread_id, request["later"])`, then `self.loop.submit(TurnRequest(thread_id, message.text))`.
   - `chat.later_remove` (`_later_remove`): the same `take` and nothing else.
   In both, a request without a "later" id is refused with `later.GONE`; it must never take the oldest.

## Tests
Create tests/control_center/test_sa3_later_ops.py. Drive the engine with a scripted model that waits on an Event, and Brain through `engine_client` from `tests.control_center.test_engine_chat` where a route is named. Wait with a deadline, never a fixed sleep.
- Ask A, and while it is being answered send B, then `chat.later` for B: the branch on show is A and a new reply to A, `later` holds B's text, and once that reply ends B is sent and answered. The order on show is A, reply, B, reply.
- `chat.later` is refused with its exact words, and changes nothing, for a lead's reply, a message of another thread, a message whose reply has ended, and a message sent when nothing was being written.
- `halt` patched to return False: refused, and the box is empty again.
- Five waiting: the sixth is refused with `later.FULL`, and the reply being written goes on.
- `chat.later_send` sends it once; a second time is refused with `later.GONE`. `chat.later_remove` removes it, and it is never sent. Without an id both refuse and take nothing.
- Another caller's user ID gets "forbidden" for all three operations; another lead's thread is refused for all three.
- Through Brain: `GET /api/v1/chat/atlas?thread=...` has `later == []`; POST `/api/v1/chat/atlas/<thread>/later/nope/send` answers 409.

## Read only these
- `sed -n '/        self._ops: dict/,/        }$/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/    def handle/,/    def thread_view/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/    def _thread(/,/    def _edit/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/    def _stop/,/    def _set/p' src/aiplatform/pipeline_engine/endpoints.py`
- `sed -n '/    def add/,$p' src/aiplatform/pipeline_engine/later.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
