---
id: REPORT-0003
title: "Phase 0b measurements on the Mac mini"
type: report
status: in-review
owner_role: ENG-2
approver: owner
created: 2026-12-20
last_reviewed: 2026-12-20
review_cadence_days: 90
risk_class: R1
work_item: null
supersedes: []
covers: [scripts/local-coder/**, tests/aiplatform/**, tests/control_center/**]
data_class: public
---

# Phase 0b measurements on the Mac mini

## Colima test time

Allow about two minutes for the full Python test step. Across nine reviewed builds
on December 19–20, 2026 UTC, the median was **120.66 seconds**. The slowest run took
**123.87 seconds**. Each run skipped one test. At this sample size the nearest-rank
95th percentile is the maximum.

| Merged commit | Tests passed | Seconds |
| --- | ---: | ---: |
| `36b813a` | 3,780 | 117.21 |
| `80e3f71` | 3,907 | 121.37 |
| `f6e523b` | 3,947 | 120.35 |
| `2286f57` | 4,027 | 120.40 |
| `72abe6f` | 4,063 | 121.69 |
| `bf3a3a3` | 4,063 | 120.66 |
| `969eaa3` | 4,083 | 120.37 |
| `97e6619` | 4,083 | 123.87 |
| `babfcad` | 4,095 | 123.09 |

For each run the reviewer exported the staged Git tree into a fresh, network-disabled
Colima container, then verified that the squash commit on main had the same tree.
The elapsed time comes from the pytest summary for this command in the isolated checkout.

```sh
python -B -m pytest -q --basetemp=/tmp/p tests/aiplatform tests/control_center --tb=short
```

The times exclude checkout, container creation, lint, agent work and GitHub CI.
The suite grew during the sample. Use these numbers to budget for verification.
A comparison of worker counts requires a separate run with fixed inputs.

## Decisions and open measurements

- Keep the [Phase 0a context setting](../phase-0a/README.md) at 64k for coding,
  reasoning and review. Revisit it when the model or hardware changes.
- Keep two workers until the concurrent decoding benchmark measures throughput,
  peak memory and interactive latency on this Mac.
- Keep mini-swe-agent for now. The CLI comparison needs a reviewed, isolated
  OpenCode image. Run both CLIs on the same five tasks. Count a task only when it
  passes review and merges without rework. Switch only if OpenCode completes at
  least one more task by that measure and requires no more total review fixes.
- Keep burst disabled. The public-task canary and a full week of eligible queue
  measurements are still open.
