---
id: TEST-PLAN-0002
title: "Regression check for ofx entities"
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
covers: [src/aiplatform/personal/finance_ofx.py, tests/aiplatform/test_personal_finance_ofx_b.py]
data_class: public
---

The _unescape function in finance_ofx.py was changed from using re.sub with a lambda lookup to a loop over _ENTITIES.items() applying str.replace sequentially. This causes double-unescaping: an input like "&amp;lt;" first becomes "&lt;" after the first str.replace for &amp;, then becomes "<" after the second str.replace for &lt;. The correct behavior is single-level unescaping, so "&amp;lt;" should remain as "&lt;". The test_entities_unescaped_once regression test verifies that "&amp;lt;" in OFX XML is unescaped to "&lt;" (the literal text), not to "<".
