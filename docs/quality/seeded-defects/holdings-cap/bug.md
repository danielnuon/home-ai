---
id: TEST-PLAN-0015
title: "Regression check for holdings cap"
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

The `parse_holdings_csv` function in `src/aiplatform/personal/finance_holdings.py` lost its row-count guard that prevented processing more than `MAX_ROWS` positions from a CSV input. The regression removed the `len(found) > MAX_ROWS` check and its associated `StatementError` raise, allowing an unbounded number of rows to be parsed. This can lead to excessive memory consumption or denial-of-service when processing large CSV files. The test `tests/aiplatform/test_personal_holdings_refusals.py::TestParseHoldingsCsvRefusals::test_max_rows_exceeded` verifies that providing more than `MAX_ROWS` synthetic positions (e.g., `AAPL0001,10` through `AAPL9999,10`) correctly raises a `StatementError` containing the words "line" and "more than".
