---
id: POLICY-0004
title: "Edge-case catalog: Files and state"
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

# Files and state

| # | Case | Why |
| --- | --- | --- |
| F1 | Missing file and missing folder | Empty result, not a crash; never created by a reader |
| F2 | Corrupt or truncated JSON, JSON of the wrong type (a list where an object is expected) | Skipped and reported |
| F3 | Atomic writes: temporary file, then replace; no temporary file left after success | Partial files |
| F4 | Permissions: files 0640, folders 0750, unless the spec says otherwise | Root-run jobs [PR 83] |
| F5 | A root-run job must not create a database another user owns (open read-only) | personal.db [PR 83] |
| F6 | SQLite opened read-only rejects writes | `mode=ro` |
| F7 | Stale `__pycache__` after restoring a file during a mutation run | A same-size mutant's .pyc ran instead of the source [C4/C5 review] |
| F8 | Long tool output from a command (thousands of lines) | The agent's context overflowed until output was cut to head and tail [C2b] |
