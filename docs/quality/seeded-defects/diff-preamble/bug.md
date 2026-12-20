---
id: TEST-PLAN-0010
title: "Regression check for diff preamble"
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
covers: [scripts/local-coder/mutate.py, tests/aiplatform/test_factory_mutate_lines.py]
data_class: public
---

The `changed_lines` function in `scripts/local-coder/mutate.py` parses unified diff output to extract modified lines. It uses a `started` flag to skip text before the first `diff --git` header. A regression set `started` to `True`, causing the parser to include a fake hunk from the commit message preamble. The test `test_text_before_first_diff_git_is_ignored` verifies that lines like `--- a/src/fake.py` and `+++ b/src/fake.py` appearing before the first `diff --git` are properly ignored and not treated as file headers.
