---
id: TEST-PLAN-0001
title: "Regression check for csv parentheses"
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
covers: [src/aiplatform/personal/finance_csv.py, tests/aiplatform/test_personal_finance_csv_b.py]
data_class: public
---

A regression in `src/aiplatform/personal/finance_csv.py` removed the validation that
ensures opening and closing parentheses in an amount string appear as a balanced pair.
For example, the string "(100" has an opening parenthesis without a matching closing
parenthesis, and "100)" has a closing parenthesis without an opening one. Both should
be rejected as invalid amounts, but after the regression the parser accepted them.
The test `tests/aiplatform/test_personal_finance_csv_b.py::test_unbalanced_parentheses_refused`
verifies that unbalanced parentheses are refused by raising `StatementError`.
