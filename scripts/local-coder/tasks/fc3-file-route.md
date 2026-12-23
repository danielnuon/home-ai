---
id: fc3-file-route
kind: feature
risk: R2
priority: 9
steps: 70
minutes: 45
data_class: public
depends_on: [fc2-file-op]
gates: [done:nl3b-recent-route]
allowed_paths:
  - src/control_center/backends/vault_client.py
  - src/control_center/backends/mock/vault.py
  - src/control_center/backends/protocols.py
  - src/control_center/routes/vault.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_fc3_file_route.py
checks:
  - python -m pytest -q tests/control_center/test_fc3_file_route.py tests/control_center/test_vault_client.py tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py
  - ruff check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_fc3_file_route.py
  - ruff format --check src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_fc3_file_route.py
  - mypy --follow-imports=silent src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/backends/vault_client.py src/control_center/backends/mock/vault.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain server: file a capture

## Goal
Brain can ask the vault service to file a capture. The models `FileCaptureRequest` and `FileCaptureResult` are already in src/control_center/contract/vault.py.
1. src/control_center/backends/protocols.py: `def file_capture(self, request: FileCaptureRequest) -> FileCaptureResult` on `Vault`, after `capture`, docstring "Move one capture to its place in the same class; `RefusedError` says why not."
2. src/control_center/backends/vault_client.py: the same method sends `brain.file` with `cls`, `rel`, `kind`, `area` and `due` as `YYYY-MM-DD` or `""`.
3. src/control_center/backends/mock/vault.py: the note under `(cls, rel)` moves to `notes/<name>` (`projects/<name>` for a project) with the new type, area and due, and `status` `active` unless it is a note. It answers a made-up `change` id like `chg-20260102-030405-a1b2c3`. Not under `captures/`, or an area of another class: RefusedError. Missing: NotFoundError.
4. src/control_center/routes/vault.py: `POST /capture/file` with that body.
5. src/control_center/page_sources.py: `"vault.file_capture": "filing a quick note",` after `vault.capture`.
src/control_center/build.py already covers paths under `/capture`; change it only if a test says the route has no page.

## Tests
Create tests/control_center/test_fc3_file_route.py, with the fixtures of tests/control_center/test_vault_client.py and tests/control_center/test_vault_routes.py.
- With the real service in the fixture: capture, then `file_capture` as a task with a date; the note is under notes/, the capture is gone, and the result's `change` is what the service answered.
- On mock data `POST /api/v1/capture` and then `POST /api/v1/capture/file` answers 200, and `/api/v1/vault-today` lists it when it is due today.
- 422 for the kind `idea`, the class `restricted` and an area with a capital letter; 404 for a missing capture; the refusal status the other routes use for a RefusedError when the area is in another class.
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `sed -n '/^class CaptureResult/,/^class JobNote/p' src/control_center/contract/vault.py`
- `sed -n '/^class Vault(/,/^class Ideas/p' src/control_center/backends/protocols.py`
- `sed -n 14,85p src/control_center/backends/vault_client.py`
- `grep -n 'def capture' -A32 src/control_center/backends/mock/vault.py`
- `cat src/control_center/routes/vault.py`
- `grep -n 'vault.capture' src/control_center/page_sources.py`
- `sed -n 1,42p tests/control_center/test_vault_client.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
