---
id: jb6-job-route
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
gates: [done:jb5-brain-job-outbox, done:fc3-file-route, done:rq6-request-wiring]
allowed_paths:
  - src/control_center/backends/mock/vault_jobs.py
  - src/control_center/backends/protocols.py
  - src/control_center/routes/vault.py
  - src/control_center/wiring.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_jb6_job_route.py
checks:
  - python -m pytest -q tests/control_center/test_jb6_job_route.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py tests/control_center/test_live_data.py tests/control_center/test_vault_routes.py
  - ruff check src/control_center/backends/mock/vault_jobs.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_jb6_job_route.py
  - ruff format --check src/control_center/backends/mock/vault_jobs.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_jb6_job_route.py
  - mypy --follow-imports=silent src/control_center/backends/mock/vault_jobs.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/backends/mock/vault_jobs.py src/control_center/backends/protocols.py src/control_center/routes/vault.py src/control_center/wiring.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain server: start a draft, triage or summary job

## Goal
1. src/control_center/backends/protocols.py: a Protocol `VaultJobs` after `Vault`, with `def start(self, request: JobStart, areas: list[tuple[str, str]]) -> JobStarted`, docstring "Hand one job to the local queue; `RefusedError` or `ConflictError` says why not." Add the field `vault_jobs: VaultJobs` at the end of `Backends`.
2. Create src/control_center/backends/mock/vault_jobs.py with `MockVaultJobs`: it keeps the requests in a list and answers ids that match the real pattern. It refuses a triage or summary without notes, as the real one does.
3. src/control_center/wiring.py: `vault_jobs=JobOutbox() if live else MockVaultJobs()`.
4. src/control_center/routes/vault.py: `POST /capture/jobs`, body `JobStart`, answer `JobStarted`, status 202. For a triage the areas are slug and name of every card in `backends.vault.areas().areas` whose class is `internal`; for the other kinds an empty list, without asking the vault.
5. src/control_center/page_sources.py: `"vault_jobs"` beside `"vault"` in the list of backends if it has one, and `"vault_jobs.start": "starting a job on your notes",`.
src/control_center/build.py already covers paths under `/capture`; change it only if a test says the route has no page.

## Tests
Create tests/control_center/test_jb6_job_route.py with the `client` fixture of tests/control_center/test_vault_routes.py.
- A summary with one note answers 202 and an id; the mock holds the request.
- A triage passes the internal areas and not the public one.
- 422 for the kind `code`, for the class `restricted` on a note and for 21 notes; the refusal status the other routes use for a RefusedError for a triage without notes.
- With live data the backend is JobOutbox (as tests/control_center/test_live_data.py builds it), and building the app writes nothing.
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `cat src/control_center/routes/vault.py`
- `sed -n '/^class JobNote/,$p' src/control_center/contract/vault.py`
- `sed -n '/^class Backends/,$p' src/control_center/backends/protocols.py`
- `sed -n '/    backends = Backends(/,$p' src/control_center/wiring.py`
- `sed -n 25,60p src/control_center/page_sources.py`
- `grep -n 'vault' src/control_center/page_sources.py`
- `sed -n '/^class JobOutbox/,$p' src/control_center/backends/job_outbox.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`
- `sed -n 1,52p tests/control_center/test_live_data.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
