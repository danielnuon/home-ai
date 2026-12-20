---
id: TEST-PLAN-0006
title: "Regression check for december end"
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
covers: [src/aiplatform/personal/recurrence.py, tests/aiplatform/test_personal_recurrence.py]
data_class: public
---

The recurrence engine contained a regression in the `_safe_day` helper that incorrectly clamped the day value to 28 for December dates. When a monthly recurrence was scheduled on the 31st and the previous occurrence was in November (which has 30 days), the next due date in December was computed as December 28 instead of December 31. This happened because the patched code used `min(day, 28)` for December instead of the correct `calendar.monthrange(year, month)[1]` which returns 31 for December. The test `tests/aiplatform/test_personal_recurrence.py::TestNextDue::test_december_and_year_end` verifies that December 31st is preserved correctly when rolling over from November 30th.
