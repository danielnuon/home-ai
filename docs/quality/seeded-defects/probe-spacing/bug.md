---
id: TEST-PLAN-0009
title: "Regression check for probe spacing"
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
covers: [scripts/local-coder/verdict.py, tests/aiplatform/test_factory_probes.py]
data_class: public
---

The probe_module function originally joined stripped probe codes with three newline characters ("\n\n\n"), producing two blank lines between probes. A regression changed the separator to two newlines ("\n\n"), producing only one blank line. The test_two_probes regression test catches this by asserting an exact string match: it builds the expected output with three newlines between the two probes and compares it against the actual result. Because the broken code produces fewer newlines, the comparison fails.
