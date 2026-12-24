---
id: ad7b-order-routes
kind: feature
risk: R1
priority: 30
steps: 80
minutes: 50
data_class: public
depends_on: [ad7-brain-orders, ad10-queue-rules, ad11-integrator-check, ob5-queue-collects, rq6-request-wiring]
allowed_paths:
  - src/control_center/backends/protocols.py
  - src/control_center/routes/build_orders.py
  - src/control_center/app.py
  - src/control_center/wiring.py
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
  - tests/control_center/test_ad7b_order_routes.py
checks:
  - python -m pytest -q tests/control_center/test_ad7b_order_routes.py tests/control_center/test_page_sources.py tests/control_center/test_live_data.py tests/control_center/test_engine_chat.py
  - ruff check src/control_center/backends/protocols.py src/control_center/routes/build_orders.py src/control_center/app.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_ad7b_order_routes.py
  - ruff format --check src/control_center/backends/protocols.py src/control_center/routes/build_orders.py src/control_center/app.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py tests/control_center/test_ad7b_order_routes.py
  - mypy --follow-imports=silent src/control_center/backends/protocols.py src/control_center/routes/build_orders.py src/control_center/app.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py
  - pydoclint src/control_center/backends/protocols.py src/control_center/routes/build_orders.py src/control_center/app.py src/control_center/wiring.py src/control_center/build.py tests/control_center/test_page_sources.py
---
# Brain: routes for Atlas's build cards

## Goal
1. src/control_center/backends/protocols.py: a Protocol `BuildOrders` with `in_thread(thread_id) -> BuildOrderList`, `send(order_id, digest) -> None` and `dismiss(order_id) -> None`, and the field `build_orders: BuildOrders | None = None` at the end of `Backends`.
2. Create src/control_center/routes/build_orders.py like routes/requests.py: GET `/build-orders?thread=<id>`, POST `/build-orders/{order_id}/send` with a BuildOrderSend body (204) and POST `/build-orders/{order_id}/dismiss` (204). Without the backend, GET gives an empty list and the POSTs raise NotFoundError("That card isn't there."). Register the router in src/control_center/app.py beside the one for requests.
3. src/control_center/wiring.py: with an engine, `EngineBuildOrders(endpoints, Outbox(), <the same requests backend that Backends gets>)`.
4. src/control_center/build.py: a hidden page entry like the one for `/idea-chats` that owns "/build-orders", so the installed Brain answers "not built" until the card exists. Add it to the `EXPECTED` table of the page-state test.

## Tests
Create tests/control_center/test_ad7b_order_routes.py:
- With the stand-in engine: a stored order is listed; send with its digest answers 204 and a wrong digest 409; a digest that isn't 64 hex digits answers 422; dismiss answers 204. Point the outbox at tmp_path.
- A POST without the CSRF header is refused like the other routes' posts.
- With the mock engine GET gives no orders.
- On live data GET answers 404 with error "not_built".
- There is no route that creates an order: a POST to `/build-orders` answers 405.

## Read only these
- `cat src/control_center/routes/requests.py`
- `cat src/control_center/contract/build_orders.py`
- `sed -n '/^class EngineBuildOrders/,$p' src/control_center/backends/build_orders.py`
- `grep -n 'requests' src/control_center/app.py src/control_center/routes/*.py`
- `sed -n '/^class Requests/,/^class [Q-Z]/p;/^class Backends/,$p' src/control_center/backends/protocols.py`
- `sed -n '/"\/idea-chats"/,/^    ),/p' src/control_center/build.py`
- `sed -n '/^def build_mock_backends/,$p' src/control_center/wiring.py`
- `grep -n 'EXPECTED' -A6 tests/control_center/test_page_sources.py`
- `sed -n 1,60p tests/control_center/test_engine_chat.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
