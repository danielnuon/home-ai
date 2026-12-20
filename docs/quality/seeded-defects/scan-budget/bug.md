---
id: TEST-PLAN-0007
title: "Regression check for scan budget"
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
covers: [src/aiplatform/vault/scan.py, tests/aiplatform/test_vault_scan.py]
data_class: public
---

The scan budget regression in src/aiplatform/vault/scan.py causes the self._notes_read counter to never advance because the increment line was removed. With MAX_NOTES set to two, the counter stays at zero instead of reaching the cap, so all three notes are read instead of stopping at two. The test test_note_cap_skips_rest_and_keeps_them_indexed catches this by creating three synthetic notes with MAX_NOTES=2, expecting exactly two indexed, one skipped, and all three remaining in the index.
