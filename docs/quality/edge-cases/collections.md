---
id: POLICY-0002
title: "Edge-case catalog: Collections"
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

# Collections

| # | Case | Why |
| --- | --- | --- |
| C1 | Empty, one and many | Every list-shaped input |
| C2 | Ties in sort keys: the order is stated and stable | Brief items, newest-first lists |
| C3 | Duplicates (same id twice, same title for two records) | Idempotence |
| C4 | A limit or `keep` boundary: exactly `keep`, `keep + 1` | Off-by-one |
| C5 | A bad entry among good ones is skipped without using up a slot | `recent()` let an unreadable file push a real brief off the list [PR 83] |
| C6 | Order of sections and groups is the documented order, including the self principal first | brief.py |

Property: the output length is `min(keep, number of good entries)`; output is sorted by the stated
key.
