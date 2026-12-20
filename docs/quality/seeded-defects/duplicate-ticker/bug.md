---
id: TEST-PLAN-0014
title: "Regression check for duplicate ticker"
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

The duplicate ticker validation was removed from `parse_holdings_csv`, so CSV rows with repeated ticker symbols no longer raise an error. The regression test `test_duplicate_ticker` in `TestParseHoldingsCsvRefusals` sends synthetic CSV data with two AAPL rows and asserts that `parse_holdings_csv` raises a `StatementError` naming the second row (line 3). This test catches the regression by confirming the check still rejects duplicates.
