---
id: rq5t-request-routes
kind: test
risk: R1
priority: 5
steps: 50
minutes: 35
data_class: public
depends_on: [rq4-mock-requests]
allowed_paths:
  - tests/control_center/test_rq5_request_routes.py
checks:
  - python -m pytest -q tests/control_center/test_rq5_request_routes.py
  - ruff check tests/control_center/test_rq5_request_routes.py
  - ruff format --check tests/control_center/test_rq5_request_routes.py
---
# Factory requests: route tests

## Goal
Test the request routes through the app on the mock backends, with the `client` fixture from tests/control_center/conftest.py.

## Tests
Create tests/control_center/test_rq5_request_routes.py:
- GET /api/v1/requests: available and three requests; no row has the keys requirements or digest.
- GET /api/v1/requests/idea-mock-a has requirements and a 64-digit digest; an unknown id gives 404.
- POST .../idea-mock-a/approve with that digest gives 204 and an empty body, and GET then shows "planning"; the same again gives 409.
- approve with another valid digest gives 409; with 63 digits, upper case, a trailing newline or no body 422, and the state stays wait_owner.
- approve of idea-mock-b gives 409, of an unknown id 404.
- POST .../idea-mock-b/cancel gives 204 and then "cancelled"; cancel of idea-mock-c gives 409, of an unknown id 404.
- On the installed Brain's live data the page is not built: every one of the four routes answers 404 with error "not_built" (use the `live` fixture the way tests/control_center/test_live_data.py does).

## Read only these
- `cat src/control_center/routes/requests.py`
- `cat src/control_center/contract/requests.py`
- `cat tests/control_center/conftest.py`
- `sed -n 1,52p tests/control_center/test_live_data.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
