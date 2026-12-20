---
id: TEST-PLAN-0012
title: "Regression check for extra cell"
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

csv.DictReader stores extra fields as a list under key None. Removing the check for that key allows an extra cell to slip through. The test test_extra_cell_in_row verifies that a row with more cells than the header raises a StatementError.
