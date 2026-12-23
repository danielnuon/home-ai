---
id: mr3-closes-route
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [mr2-closes-ops]
allowed_paths:
  - src/control_center/backends/ops/engine.py
  - src/control_center/backends/mock/engine_records.py
  - src/control_center/backends/protocols.py
  - src/control_center/routes/records.py
  - src/control_center/page_sources.py
  - tests/control_center/test_mr3_closes_route.py
checks:
  - python -m pytest -q tests/control_center/test_mr3_closes_route.py tests/control_center/test_ops_finance.py tests/control_center/test_records_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py
  - ruff check src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/backends/protocols.py src/control_center/routes/records.py src/control_center/page_sources.py tests/control_center/test_mr3_closes_route.py
  - ruff format --check src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/backends/protocols.py src/control_center/routes/records.py src/control_center/page_sources.py tests/control_center/test_mr3_closes_route.py
  - mypy --follow-imports=silent src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/backends/protocols.py src/control_center/routes/records.py src/control_center/page_sources.py
  - pydoclint src/control_center/backends/ops/engine.py src/control_center/backends/mock/engine_records.py src/control_center/backends/protocols.py src/control_center/routes/records.py src/control_center/page_sources.py
---
# Brain server: the monthly closes

## Goal
The models `FinanceCloses` and `FinanceClose` are already in src/control_center/contract/records.py.
1. src/control_center/backends/protocols.py, after `figure_sources`: `finance_closes(self, principal: Principal, step_up: str | None = None) -> FinanceCloses` ("The months with a filed close, newest first.") and `finance_close(self, principal: Principal, month: str, step_up: str | None = None) -> FinanceClose` ("One filed close; `NotFoundError` when that month has none.").
2. src/control_center/backends/ops/engine.py: both, written like `figure_sources`, with the operations `finance.closes` and `finance.close` (`month=month`). The proof goes on unchanged. Keep only text entries of `months`. A `text` that isn't a string raises `NotFoundError("No close is filed for that month.")`.
3. src/control_center/backends/mock/engine_records.py: two made-up months for `owner` with a short text each, none for the others.
4. src/control_center/routes/records.py, after the sources route: `GET /finance/{principal}/closes` and `GET /finance/{principal}/closes/{month}`, both with `step_up: StepUp = None`.
5. src/control_center/page_sources.py: `"engine.finance_closes": "the monthly closes",` and `"engine.finance_close": "one monthly close",` in their alphabetical places.

## Tests
Create tests/control_center/test_mr3_closes_route.py. Use the fake daemon of tests/control_center/test_ops_finance.py.
- The proof header reaches the daemon unchanged for both; an answer that the passkey is needed gives the same status as for the overview.
- The months and the text arrive; a daemon answer without `months`, or with a number among them, doesn't break the list; a null text gives 404.
- On mock data the owner has two months and `mom` none, and an unknown month gives 404.
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `sed -n '/^class FinanceCloses/,/^# Setup/p' src/control_center/contract/records.py`
- `sed -n '/    def figure_sources/,/    def run_restore_drill/p' src/control_center/backends/ops/engine.py`
- `sed -n '/    def figure_sources/,/    def /p' src/control_center/backends/mock/engine_records.py`
- `sed -n 560,575p src/control_center/backends/protocols.py`
- `sed -n 1,30p src/control_center/routes/records.py`
- `sed -n '/figure_id}/,/^@router.post..setup/p' src/control_center/routes/records.py`
- `sed -n 115,130p src/control_center/page_sources.py`
- `sed -n 1,80p tests/control_center/test_ops_finance.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
