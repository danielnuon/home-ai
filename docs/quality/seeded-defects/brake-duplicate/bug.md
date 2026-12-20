---
id: TEST-PLAN-0011
title: "Regression check for brake duplicate"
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
covers: [scripts/local-coder/merge_policy.py, tests/aiplatform/test_factory_brake.py]
data_class: public
---

The brake mechanism in merge_policy.py uses .index(latest) to find the first occurrence of a duplicate bad record, then slices from after that position. This wrongly counts clean records between the first and last occurrence of the bad record, so the brake can release early. The working code uses bad[-1] + 1 to slice from after the last occurrence. The test test_brake_equal_records_use_latest_position creates a history with a bad record, ten clean records, and the same bad record again. With the bug, the brake does not trigger because the clean records are counted; with the fix, the brake correctly triggers.
