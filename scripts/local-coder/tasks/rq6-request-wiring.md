---
id: rq6-request-wiring
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [rq3-decide, rq4-mock-requests]
allowed_paths:
  - src/control_center/wiring.py
  - src/control_center/app.py
  - tests/control_center/test_rq6_request_wiring.py
checks:
  - python -m pytest -q tests/control_center/test_rq6_request_wiring.py tests/control_center/test_page_sources.py tests/control_center/test_live_data.py tests/control_center/test_page_fingerprints.py
  - ruff check src/control_center/wiring.py src/control_center/app.py tests/control_center/test_rq6_request_wiring.py
  - ruff format --check src/control_center/wiring.py src/control_center/app.py tests/control_center/test_rq6_request_wiring.py
  - mypy --follow-imports=silent src/control_center/wiring.py src/control_center/app.py
  - pydoclint src/control_center/wiring.py src/control_center/app.py
---
# Factory requests: use the real export on live data

## Goal
1. In src/control_center/wiring.py the `requests` field becomes, when `live`, `FileRequests(EXPORT_PATH.with_name(EXPORT_NAME), Outbox())` (`EXPORT_PATH` from control_center/backends/local_queue.py, `EXPORT_NAME` from control_center/backends/requests.py); otherwise it stays `MockRequests()`. Remove the comment on that line.
2. In src/control_center/app.py, where live data replaces `local_queue`, also pass `requests=FileRequests(config.queue_export.with_name(EXPORT_NAME), Outbox())`.
Change nothing else. The page stays "not built": its entry in build.py is not cleared until the page exists, so the `EXPECTED` table in test_page_sources.py stays as it is.

## Tests
Create tests/control_center/test_rq6_request_wiring.py:
- With mock data the backend is MockRequests; with live data it is FileRequests (read `app.state.backends`, with the config fixtures test_live_data.py uses).
- With `queue_export` set to tmp_path/"queue.json" and a work.json with one good item beside it, `app.state.backends.requests.overview()` holds that item.
- Without the file it gives available False and doesn't raise; building the app writes nothing.
- GET /api/v1/requests on live data still answers 404 with error "not_built".

## Read only these
- `sed -n 1,35p src/control_center/wiring.py`
- `sed -n '/    backends = Backends(/,$p' src/control_center/wiring.py`
- `sed -n '/^def create_app/,/    states = derive/p' src/control_center/app.py`
- `sed -n '/^class FileRequests/,/    def overview/p' src/control_center/backends/requests.py`
- `cat tests/control_center/conftest.py`
- `sed -n 1,52p tests/control_center/test_live_data.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
All checks pass.
