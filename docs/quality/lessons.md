---
id: POLICY-0007
title: "Review checklist for the local planner"
type: policy
status: in-review
owner_role: QA-2
approver: owner
created: 2026-12-31
last_reviewed: 2026-12-31
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [scripts/local-coder/plan_context.py]
data_class: public
---

# Review checklist for the local planner

- Test the public path end-to-end with fixed synthetic inputs.
- Prove both wrong and right inputs produce the expected results.
- Use the pending state for eligible tasks. The queued event records when they arrived.
- Test one-shot iterable inputs with a single iterator across several paths so a second path is not silently missed.
- Never use real services or secrets in tests. Use temporary files for test data.
- Preserve unrelated changes and existing assertions. Do not weaken tests.
- Changes to protected paths need a special independent review and must be left out of automatic plans.
