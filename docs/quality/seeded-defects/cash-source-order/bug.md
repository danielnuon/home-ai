---
id: TEST-PLAN-0005
title: "Regression check for cash source order"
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
covers: [src/aiplatform/personal/finance_view.py, tests/aiplatform/test_personal_finance_view_d.py]
data_class: public
---

In _resolve_cash the Figure requires sorted source ids b2 then z1. Removing the sort passes z1 then b2 and causes FigureError. The test test_cash_rows_when_money_in_ids_sort_after_money_out creates money-in row z1 and money-out row b2, verifying the display order is z1 then b2 with net cents 3000. The sorted source ids and display order are different orderings.
