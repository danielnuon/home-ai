---
id: f2rep8-snapshot-guide
kind: docs
risk: R0
priority: 2
steps: 25
minutes: 25
data_class: public
depends_on: [f2rep5-report-guide]
allowed_paths:
  - docs/engineering/factory-comparison.md
checks:
  - python -m pytest -q tests/test_docs_frontmatter.py
  - grep -Fq prefill_ms docs/engineering/factory-comparison.md
  - test "$(wc -l < docs/engineering/factory-comparison.md)" -lt 90
---
# Describe the file that the comparison report really reads

## Goal
The guide lists fields that the file does not have (`costs`, `lean`) and leaves out five that it needs, and it lacks the front matter every document here must have. Replace it.

## Step 1
Save this script in /tmp and run it from /work with `python3`, exactly as it is:

```python
"""Write the corrected guide."""

from pathlib import Path

GUIDE = """\
---
id: GUIDE-0004
title: "Scoring the factory comparison"
type: runbook
status: in-review
owner_role: KNW-1
approver: owner
created: 2026-12-31
last_reviewed: 2026-12-31
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [scripts/local-coder/comparison_report.py]
data_class: internal
---

# Scoring the factory comparison

How to score the comparison of the lean path and the life cycle
([build spec](../spec/build-spec-v2.md), §9.3.6). It has not run yet. The report only reads one
file and prints totals: it starts nothing and changes no switch.

## Who does what

The **operator** picks a private seed before any result exists. `comparison.assign_arms` splits the
twenty slices into ten and ten, and `comparison_input.audit_keys` gives each slice a neutral label
from `case-01` to `case-20` with the same seed. The operator keeps both lists and the seed, and
records every attempt, failed ones too.

The **judge** sees only the case labels and the code to review, never the seed, the names, the arms
or the times. For each case the judge counts blocking findings, fixes and surviving mutants.

## The snapshot file

One private JSON file (UTF-8, at most 262,144 bytes) with exactly these fields:

| Field | Type | Holds |
| --- | --- | --- |
| `version` | whole number | always `1` |
| `seed` | whole number | the private seed |
| `groups` | object: slice to list of task ids | twenty slices, each task in one slice |
| `attempts` | object: task id to whole number | how many attempts the task had, counted by hand |
| `rows` | list of objects | one per attempt, as in `metrics.jsonl` |
| `findings` | object: `case-01` to `case-20` | the judge's counts |

A row needs `id` (text), `attempt` (whole number from 1), `prefill_ms`, `decode_ms` and `wall_s`
(numbers from 0). Other fields and rows of other tasks are ignored. A finding holds exactly
`blocking`, `fixes` and `survived` (whole numbers from 0). A made-up row:

@@@json
{"id": "example-task", "attempt": 1, "prefill_ms": 1200.0, "decode_ms": 3400.0, "wall_s": 9.5}
@@@

## Run it

@@@bash
~/home-ai/local-coder/.venv/bin/python scripts/local-coder/comparison_report.py SNAPSHOT.json
@@@

It prints the totals of `lean` and `lifecycle` and `keep_lifecycle`. A missing or repeated attempt,
a repeated field or any other unclear input gives only "Comparison unavailable." and exit code 2.

`keep_lifecycle` is false only when the life cycle has **at least as many** blocking findings as the
lean path **and** used **more than twice** its model time. At exactly twice, the life cycle stays.

## What the report can't show

It trusts the file. Check separately that every attempt is in it, that the judge didn't know the
arms, and that the times come from the real runs.
"""
# The fences are written as @@@ here, because this script sits inside one.
Path("docs/engineering/factory-comparison.md").write_text(GUIDE.replace("@@@", "`" * 3))
```

## Read only these
- `sed -n 1,20p docs/engineering/factory-comparison.md`

## Boundaries
Only the listed path. Change nothing beyond the step. No network, no new packages.

## Done when
All checks pass.
