---
id: vc16-mock-destinations
kind: fix
risk: R1
priority: 11
steps: 40
minutes: 25
data_class: public
depends_on: [vc12-capture-class-picker]
allowed_paths:
  - src/control_center/backends/mock/vault.py
  - tests/control_center/test_vc16_mock_destinations.py
checks:
  - python -m pytest -q tests/control_center/test_vc16_mock_destinations.py tests/control_center/test_vault_routes.py tests/control_center/test_capture_destinations.py
  - ruff check src/control_center/backends/mock/vault.py tests/control_center/test_vc16_mock_destinations.py
  - ruff format --check src/control_center/backends/mock/vault.py tests/control_center/test_vc16_mock_destinations.py
  - mypy --follow-imports=silent src/control_center/backends/mock/vault.py
  - pydoclint src/control_center/backends/mock/vault.py
---
# Brain on mock data: say where a quick note may go

## Finding
The page for quick notes now offers only `destinations` from `GET /api/v1/areas`. The mock backend sends none, so on mock data nothing can be saved.

## Goal
In src/control_center/backends/mock/vault.py, `areas` also passes `destinations=`: one `CaptureDestination` for each entry of `AREAS` whose class is `internal`, sorted by name. The real vault has a captures folder only for that class. Change nothing else.

## Tests
Create tests/control_center/test_vc16_mock_destinations.py with the `client` fixture of tests/control_center/test_vault_routes.py.
- `GET /api/v1/areas`: `destinations` is not empty, sorted by name, every `cls` is `internal`, and the slugs are those of the mock's internal areas.
- `POST /api/v1/capture` answers 200 for every one of them.

## Read only these
- `sed -n 1,60p src/control_center/backends/mock/vault.py`
- `grep -n 'def areas' -A10 src/control_center/backends/mock/vault.py`
- `grep -n "class CaptureDestination" -A10 src/control_center/contract/vault.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_*contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
