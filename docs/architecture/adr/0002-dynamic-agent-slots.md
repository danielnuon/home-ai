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

On 2026-12-24 the queue went from 2 to 4 parallel agents with batched decode (R-64). The Owner
then asked to add agents one at a time from 4, measuring each count against fixed targets before
adding the next. Until now the count is a number in `queue/workers`
that a person or the lead changes by hand. The Owner asked for a system that sets it, and that
shares the slots between main tasks and their subtasks instead of a fixed split.

Every limit on the count is a setting of ours, not a design limit: `--batch-streams` and
`LOCAL_CONCURRENCY_LIMIT` (8) in the MLX worker, `WORKERS_MAX` (8) in `task_queue.py`, and the VM's
development lane (6144 MB, no swap) inside an 8 GB VM (`config/policy.yaml`, rendered into
`config/colima.yaml`). The allocator never passes the current settings; raising a setting is a
separate change, and a change to the lane or the VM goes through the full review because it is
containment policy.

## Targets every added agent must keep

The count goes from N to N+1 only after N+1 has held all of these over at least 20 finished real
tasks, compared with N. When one agent's gain is too small to tell from noise, the step is
measured for longer; steps are never skipped. A memory or chat miss drops back one at once; the
other targets are judged at the end of the step. When a step fails, the count goes back one and
stays there.

| Target | Threshold | Measured from |
| --- | --- | --- |
| Extra speed | combined decode tokens/s rises by at least half a fair share: at least 0.5/N | `metrics.jsonl` decode_ms and tokens_out (ms1, ms2) |
| Work done | accepted tasks per hour does not fall | `metrics.jsonl` result |
| Quality | pass rate within 5 points of the 4-agent baseline (not of the step below, which would let it drift down) | `metrics.jsonl` result, first attempts only |
| Speed per agent | median decode speed per stream at least 15 tokens/s | decode_ms and tokens_out per attempt |
| Owner chat | first word of a reply within 3 s | not measured yet (to add: worker logs time to first token for interactive calls) |
| Memory | no pressure warning, no swap growth of more than 256 MB in the window (changed 2026-12-31; it was any growth), no sandbox killed for memory | `occupancy.jsonl` pressure_level and swap_used_mb (ms3, ms4); exit 137 not recorded yet |

Live pass rate and tasks per hour depend heavily on the task mix: on 2026-12-23 and 24 the pass
rate ranged from 41% to 88% across windows at similar counts. So the quality and work targets
compare windows with a similar mix (first attempts, same risk classes). When the verdict is in
doubt, the fixed benchmark set (12 specs in `~/home-ai/bench`) is replayed at both counts.

## Decision (proposed)

One allocator inside the queue supervisor. It follows plain rules: no model calls and no
network access.

**Total.** The allocator automates the hand procedure above. Every 10 minutes it checks the
targets for the current step.
- Step down at once when the memory or chat target fails, and after a window where the quality or
  speed-per-agent target fails.
- Step up by one only when every target held over the step's 20 or more finished tasks, ready
  tasks are waiting, and the last step up passed the extra-speed target.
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
target that last changed it, with the time), and `workers_pinned`. Jobs shows them.

## Going past 8

What the Mac holds (estimates, to be checked by measurement): the model peaked at 23.2 GB at
2 to 4 streams. Its hybrid attention keeps per-stream cache small, so 12 to 16 streams should add
a few GB. The VM takes its configured memory, and macOS, Brain and services need about 8 GB. Of 64 GB:
- 12 agents: lane about 9 GB, VM 12 GB. Total about 23 + 3 + 12 + 8 = 46 GB.
- 16 agents: lane about 12 GB, VM 16 GB. Total about 23 + 4 + 16 + 8 = 51 GB.
Both fit. The likelier limit is decode speed per stream: 132 tokens/s across 4 streams is
33 each, and the per-agent floor of 15 would be crossed somewhere around 10 to 12 streams if the
gain keeps flattening. The VM's 8 CPUs are shared by every sandbox's tests.

Changes needed for 12 or 16, in one PR and one install:
1. `LOCAL_CONCURRENCY_LIMIT` and `WORKERS_MAX` to 16, and `--batch-streams` to the target.
2. In `config/policy.yaml`, the development lane to 1 GB per agent and the VM memory to match,
   re-rendering `config/colima.yaml`. Full review, and the containment suite's memory test is
   updated with it.
3. Owner: approve the Brain update. The install restarts the VM, so running tasks are retried.

## Order

1. By hand, one agent at a time from 4 (2026-12-24 on): PR 320 raises the worker's batch and
   the queue maximum to 8 as headroom, so each step is only a change to `queue/workers`. The
   4-agent baseline is saved on the Mac in `~/home-ai/bench/concurrency/`. ms1 to ms4 add decode speed, batch size, memory pressure and
   swap to the queue's records.
2. Add the two missing measurements: chat time to first token in the worker, and sandboxes
   killed for memory (exit 137) in `metrics.jsonl`.
3. Build the total part (automating step 1): the target checks, the step rule, the cooldown and the export fields.
4. Past 8: the changes above, only once the steps up to 8 have passed every target.
5. The subtask share waits until Atlas helpers (read-only subagents) exist and the Owner has
   approved building them.

## Consequences

- No install is needed to change the count; installs only move the ceilings.
- Some signals (Mac memory pressure, chat latency) are read from the host, so the allocator
  needs read-only access to them. Nothing in the allocator can raise a ceiling.
- A wrong threshold costs throughput, not safety: the ceilings and the chat pause stay.
