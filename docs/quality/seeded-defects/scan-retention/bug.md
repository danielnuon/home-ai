---
id: TEST-PLAN-0008
title: "Regression check for scan retention"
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

When scanning notes past the MAX_NOTES cap, the code added each file path to the
_seen set before checking the cap. A regression moved self._seen.add(rel) below the
MAX_NOTES early continue, causing notes that were already in the index to be evicted
from _seen when they exceeded the read limit. This means an existing note that was
previously indexed could be removed from the index on a subsequent scan. The
regression is reproduced by test_note_cap_skips_rest_and_keeps_them_indexed, which
creates three notes, sets MAX_NOTES to two, and verifies that all three remain in
the index after scanning.
