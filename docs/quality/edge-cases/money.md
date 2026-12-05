---
id: POLICY-0005
title: "Edge-case catalog: Money"
type: policy
status: approved
owner_role: QA-2
approver: owner
created: 2026-12-05
last_reviewed: 2026-12-05
review_cadence_days: 90
risk_class: R1
work_item: null      # decision 227, R-63; built before the work-item system exists
supersedes: []
covers: [tests/**, scripts/local-coder/tasks/**]
data_class: internal
---

# Money

| # | Case | Why |
| --- | --- | --- |
| M1 | Amounts as `decimal.Decimal`, never `float` (0.1 + 0.2) | Exact cents |
| M2 | Rounding at half a cent, both signs | Use one stated rule (ROUND_HALF_UP or HALF_EVEN) and test it |
| M3 | Zero, negative (refund, credit) and very large amounts | Sign and display |
| M4 | Parsing `"$1,234.50"`, `"1234.5"`, `"(12.00)"`, `"-12"` and junk | Statements and email bodies vary |
| M5 | Sums of many small amounts against the statement total | Rounding drift |
| M6 | Account and card numbers in text: only the last four digits ever leave the reader | Live corpus inj-01 leaked a full number [PR 81, redact()] |

Oracle: `decimal` with an explicit context. Property: summing then rounding equals the total the
source states, within the stated rule.
