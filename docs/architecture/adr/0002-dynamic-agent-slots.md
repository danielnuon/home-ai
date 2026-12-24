---
id: ADR-0002
title: "Dynamic agent slots: one allocator for the total and the shares"
type: adr
status: draft
owner_role: ARC-1
approver: owner
created: 2026-12-24
last_reviewed: 2026-12-24
review_cadence_days: 180
risk_class: R1
work_item: null
supersedes: []
covers: [scripts/local-coder/task_queue.py, src/aiplatform/inference/worker.py]
data_class: public
---
# Dynamic agent slots

## Context

On 2026-12-24 the queue went from 2 to 4 parallel agents with batched decode (R-64), and the
Owner chose to overshoot to 8 and tune down. Until now the count is a number in `queue/workers`
that a person or the lead changes by hand. The Owner asked for a system that sets it, and that
shares the slots between main tasks and their subtasks instead of a fixed split.

Hard ceilings that no allocator may pass:
- The MLX worker's batch: `--batch-streams` (at most `LOCAL_CONCURRENCY_LIMIT` = 8 in
  `inference/worker.py`).
- The VM's development lane: 6144 MB, no swap (`config/policy.yaml`, rendered into
  `config/colima.yaml`), shared by every queue sandbox.
- `WORKERS_MAX` in `task_queue.py`.

## Decision (proposed)

One allocator inside the queue supervisor. It follows plain rules: no model calls and no
network access.

**Total.** Every 10 minutes the allocator moves the count by at most one step, between 1 and the
lowest ceiling above.
- Step down at once on any of these: memory pressure warning or swap growing on the Mac; a
  sandbox killed for memory (exit 137) or the development lane at 90% of its limit; Owner chat
  time to first token above its target; pass rate in the last 20 finished tasks more than 10
  points below the step below.
- Step up only when all of these hold: the previous step-up improved combined tokens per
  second by at least 10%, ready tasks are waiting, and nothing above fired in the last
  30 minutes.
- Cooldown of 30 minutes after any change, so the count doesn't flap.
- The Owner can pin a number (`queue/workers` keeps working as the pin), and a pin always wins.

**Shares.** Each task asks the allocator for a slot.
- Owner chat is never queued here: the worker already pauses batch streams while an
  interactive call runs.
- Then waiting work by priority, as the queue does today.
- Once subtasks exist, a small guaranteed minimum (1 slot) goes to subtasks of running
  parents, so a parent can't starve its own helpers. Idle guaranteed slots are lent to other
  work.
- A parent that waits on its subtasks gives up its slot until they finish.

**Visibility.** The queue export carries `workers` (the current total), `workers_reason` (the
rule that last changed it, with the time), and `workers_pinned`. Jobs shows them.

## Order

1. Measure by hand at 8 and below (2026-12-24): those numbers set the thresholds above.
2. Build the total part (useful now): signal readers, the step rule, the cooldown and the export
   fields. Specs for the queue.
3. The subtask share waits until Atlas helpers (read-only subagents) exist and the Owner has
   approved building them.

## Consequences

- No install is needed to change the count; installs only move the ceilings.
- Some signals (Mac memory pressure, chat latency) are read from the host, so the allocator
  needs read-only access to them. Nothing in the allocator can raise a ceiling.
- A wrong threshold costs throughput, not safety: the ceilings and the chat pause stay.
