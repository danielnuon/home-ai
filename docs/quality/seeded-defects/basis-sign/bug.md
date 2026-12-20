---
id: TEST-PLAN-0013
title: "Regression check for basis sign"
type: test-plan
status: in-review
owner_role: QA-2
approver: owner
created: 2026-12-20
last_reviewed: 2026-12-20
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [src/aiplatform/personal/finance_holdings.py, tests/aiplatform/test_personal_holdings_refusals.py]
data_class: public
---

The `parse_holdings_csv` function in `src/aiplatform/personal/finance_holdings.py` had a guard that raised a `StatementError` when a cost basis was negative, such as `-$100.00` on line 2 of a CSV row. That guard was removed, allowing negative cost values to pass through silently. The regression test `test_negative_cost_basis` catches this defect by feeding a CSV with a negative cost basis and asserting that `parse_holdings_csv` raises a `StatementError` containing "line 2" and "negative cost basis". Without the guard, the test fails because the function no longer rejects the invalid input.
