---
id: ad4b-order-store
kind: feature
risk: R1
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [ad4a-order-text]
allowed_paths:
  - src/aiplatform/pipeline_engine/build_orders.py
  - tests/aiplatform/test_ad4b_order_store.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad4b_order_store.py tests/aiplatform/test_ad4a_order_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/pipeline_engine/build_orders.py tests/aiplatform/test_ad4b_order_store.py
  - ruff format --check src/aiplatform/pipeline_engine/build_orders.py tests/aiplatform/test_ad4b_order_store.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/build_orders.py
  - pydoclint src/aiplatform/pipeline_engine/build_orders.py
---
# Atlas: keep the build orders

## Goal
In src/aiplatform/pipeline_engine/build_orders.py write the bodies of `BuildOrders.propose`, `in_thread`, `check` and `settle` exactly as the docstrings say. Use private helpers with docstrings: one that lapses old orders, one that turns a row into a BuildOrder (with `digest_of`), one that reads an open order or raises. Times are stored as `self.clock().isoformat()`. SQL always uses `?` parameters. These are the last stubs: delete `_not_written`, the NoReturn import and the `# noqa: DOC502` marks that are no longer needed.

## Tests
Create tests/aiplatform/test_ad4b_order_store.py:
Use `sqlite3.connect(":memory:", isolation_level=None)`, an `RLock` and a clock the test can move.
- A `new` order is open, its item is its id, its text is `request_text(...)`, and `in_thread` of another chat is empty.
- Each refusal in the docstring of `propose`, with its exact words and no new row: a bad kind; a second order for one reply; a fourth open order; stopping an unknown id, "ob2-collect", an open order, and a dismissed one; a second open stop for the same item.
- A `stop` of a sent order carries that order's title and id.
- `check` returns an open order and changes nothing; it refuses another digest, an unknown id, and a sent, dismissed or lapsed order.
- `settle` to sent and to dismissed sets `decided`; a second settle, and the state "open", are refused.
- An order opened 7 days and 1 second ago is lapsed for every method, and no longer counts as open; one of exactly 7 days is not.
- A second BuildOrders on the same connection sees the same rows.

## Read only these
- `sed -n '1,/^def new_id/p;/^class BuildOrders/,$p' src/aiplatform/pipeline_engine/build_orders.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This decides what the Owner approves: an independent reviewer reads every line.

## Done when
All checks pass.
