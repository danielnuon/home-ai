---
id: mr2-closes-ops
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
depends_on: [mr1-read-closes]
allowed_paths:
  - src/aiplatform/operations/service.py
  - tests/aiplatform/test_mr2_closes_ops.py
checks:
  - python -m pytest -q tests/aiplatform/test_mr2_closes_ops.py tests/aiplatform/test_finance_view_step_up.py tests/aiplatform/test_finance_import_brain.py
  - ruff check src/aiplatform/operations/service.py tests/aiplatform/test_mr2_closes_ops.py
  - ruff format --check src/aiplatform/operations/service.py tests/aiplatform/test_mr2_closes_ops.py
  - mypy --follow-imports=silent src/aiplatform/operations/service.py
  - pydoclint src/aiplatform/operations/service.py
---
# Scheduler daemon: finance.closes and finance.close

## Goal
In src/aiplatform/operations/service.py:
1. Add `"finance.closes"` and `"finance.close"` to `BRAIN_OPS`.
2. A field `monthly_dir: Path = monthly_job.MONTHLY_DIR` on `OpsService`, next to `restricted_path`.
3. In `_finance`, before the `figure_id` line: `finance.closes` returns `finance_closes.list_closes(...)`, and `finance.close` returns `finance_closes.read_close(...)` with `str(request.get("month", ""))`. Pass the same settings, path and `stepped_up` as for the overview, and `folder=self.monthly_dir`. Today an unknown `finance.` operation falls through to the figure's rows; make that read run only for `finance.sources` and raise `finance_ops.FinanceRefusedError("Unknown request.")` for anything else.

## Tests
Create tests/aiplatform/test_mr2_closes_ops.py in the style of tests/aiplatform/test_finance_view_step_up.py.
- Without a proof both operations answer that the passkey is needed; with a good proof the list comes back; a second read within five minutes needs no new proof, and after five minutes it does.
- A proof the gate refuses opens nothing.
- With the kill switch on, a live grant no longer opens a close (as that file tests it for the overview).
- `finance.close` gives the filed text, and None for another month.
- A caller that isn't Brain or root is refused as for the overview.

## Read only these
- `sed -n 1,130p src/aiplatform/operations/service.py`
- `sed -n '/    def _finance(/,/    def _import(/p' src/aiplatform/operations/service.py`
- `grep -n '_stepped_up' -A32 src/aiplatform/operations/service.py | sed -n 1,45p`
- `sed -n 1,110p tests/aiplatform/test_finance_view_step_up.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
