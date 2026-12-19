---
id: sd5-cashflow-crash
kind: docs
priority: 35
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - docs/quality/seeded-defects/sd5-cashflow-crash/
checks:
  - ls scripts/local-coder/tasks/drafts/seeded/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/seeded/*.md')]"
---
# Seeded defects: cash-flow sources crash

## Goal
Create 3 fixtures under `docs/quality/seeded-defects/sd5-cashflow-crash/` that reintroduce
the cash-flow sources crash bug from commit b66d1ca.

## Fixtures to create

### 1. `docs/quality/seeded-defects/sd5-cashflow-crash/defect.diff`
A unified diff against `src/aiplatform/personal/finance_view.py` that reintroduces the
cash-flow crash: the `cash_flow` function accesses `row["id"]` and `row["amount_cents"]`
but the SQL query only selects `t.id` and `t.amount_cents` without the `t.category`
column, causing a KeyError when the function tries to access `row["category"]` for
transactions that have a category set.

### 2. `docs/quality/seeded-defects/sd5-cashflow-crash/bug.md`
One paragraph: the `cash_flow` function in `finance_view.py` builds `money_in` and
`money_out` `Figure` objects with `sources` from transaction ids, but when a transaction
has a non-NULL category, the function tries to access `row["category"]` which is not
selected in the SQL query. This causes a `KeyError` crash when computing cash flow for
months that have categorized transactions.

### 3. `docs/quality/seeded-defects/sd5-cashflow-crash/meta.json`
```json
{"id": "sd5-cashflow-crash", "path": "src/aiplatform/personal/finance_view.py", "commit_fixed": "b66d1ca", "test": "test_cash_flow_with_categories"}
```

## Rules
- Write no function bodies. The diffs must be valid unified diffs that `git apply --check`
  accepts.
- `bug.md` is exactly one paragraph.
- `meta.json` has exactly the four keys listed above.
- Standard library only. No network.
