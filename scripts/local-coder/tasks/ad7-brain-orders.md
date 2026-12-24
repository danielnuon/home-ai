---
id: ad7-brain-orders
kind: feature
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad6-order-ops]
allowed_paths:
  - src/control_center/backends/build_orders.py
  - tests/control_center/test_ad7_brain_orders.py
checks:
  - python -m pytest -q tests/control_center/test_ad7_brain_orders.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/build_orders.py tests/control_center/test_ad7_brain_orders.py
  - ruff format --check src/control_center/backends/build_orders.py tests/control_center/test_ad7_brain_orders.py
  - mypy --follow-imports=silent src/control_center/backends/build_orders.py
  - pydoclint src/control_center/backends/build_orders.py
---
# Brain: send a build order to the queue

## Goal
In src/control_center/backends/build_orders.py write the bodies of `in_thread`, `send` and `dismiss` exactly as the docstrings say, with one private helper that calls the engine and raises for an answer that isn't ok. They are the last stubs: delete `_not_written` and the NoReturn import.

## Tests
Create tests/control_center/test_ad7_brain_orders.py:
Use `build_standin()` and a real `Outbox` on tmp_path; make orders with `parts.orders.propose`.
- `in_thread` gives the cards in order with `message_id` set to the reply.
- `send` of a new order leaves exactly one file, "<id>.request.md", holding the order's text byte for byte, and the order is sent.
- `send` of a stop calls `requests.cancel` once with the item (use a small fake) and leaves no file of its own. When the fake raises ConflictError("This request is already finished."), that comes out and the card stays open.
- Nothing is written and the order stays open when: the digest is another valid one; the id is unknown (NotFoundError); the outbox folder is missing (ConflictError).
- A second `send` raises ConflictError and writes nothing. When `build.settle` fails after the file was written (patch `handle` for that op), the card is still open and the file is there once.
- `dismiss` writes nothing; a dismissed card can't be sent.

## Read only these
- `cat src/control_center/backends/build_orders.py`
- `cat src/control_center/contract/build_orders.py`
- `sed -n '/^class Outbox/,$p' src/control_center/backends/outbox.py`
- `cat src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This is where a card becomes work: an independent reviewer reads every line.

## Done when
All checks pass.
