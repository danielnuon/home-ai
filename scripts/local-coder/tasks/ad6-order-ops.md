---
id: ad6-order-ops
kind: feature
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad5-start-tool]
allowed_paths:
  - src/aiplatform/pipeline_engine/build_order_ops.py
  - src/aiplatform/pipeline_engine/standin.py
  - tests/aiplatform/test_ad6_order_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad6_order_ops.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/build_order_ops.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_ad6_order_ops.py
  - ruff format --check src/aiplatform/pipeline_engine/build_order_ops.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_ad6_order_ops.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/build_order_ops.py src/aiplatform/pipeline_engine/standin.py
  - pydoclint src/aiplatform/pipeline_engine/build_order_ops.py src/aiplatform/pipeline_engine/standin.py
---
# Atlas: the engine operations for build orders

## Goal
1. Create src/aiplatform/pipeline_engine/build_order_ops.py with one public function `order_ops(orders: BuildOrders, audit: AuditSink) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]`. It returns three operations:
   - `build.orders`: `{"orders": [...]}`, `dataclasses.asdict` of `orders.in_thread(<request["thread"]>)`.
   - `build.check`: `{"order": ...}` from `orders.check(<order>, <digest>)`.
   - `build.settle`: `{"order": ...}` from `orders.settle(<order>, <state>)`, then `audit.emit({"event": "build_order", "order": <id>, "kind": <kind>, "state": <state>})`. The audit line never holds the title or the text.
   A request field that is missing or not a string counts as "". An OrderError becomes an EndpointError with the same words.
2. src/aiplatform/pipeline_engine/standin.py, in `assemble`: `endpoints.serve(order_ops(orders, audit))` after the other `endpoints.serve` lines.

## Tests
Create tests/aiplatform/test_ad6_order_ops.py:
- Through `parts.endpoints.handle(os.getuid(), {"op": ...})`: orders lists what `parts.orders.propose` stored; check gives the order; a wrong digest gives ok False with the reason "The card changed. Read it again."
- settle to "sent" closes it and leaves one audit event without the title or text; a second settle is refused and adds none.
- Another user id is refused with "forbidden" for all three.
- Missing fields give ok False, not an exception.
- No operation makes an order: none of the three names is "build.propose", and the served names are exactly these three more than before.

## Read only these
- `sed -n '/^class BuildOrder:/,/^def _not/p;/^class BuildOrders/,$p' src/aiplatform/pipeline_engine/build_orders.py`
- `sed -n '/^def assemble/,/^def build_standin/p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/    def serve/,/    # Views/p' src/aiplatform/pipeline_engine/endpoints.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This carries the Owner's approval: an independent reviewer reads every line.

## Done when
All checks pass.
