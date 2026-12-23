---
id: lv7-scheduled-now
kind: feature
risk: R1
priority: 36
steps: 60
minutes: 35
data_class: public
depends_on: [lv6-schedule-events]
allowed_paths:
  - src/control_center/web/src/pages/agents/ScheduledNow.tsx
  - src/control_center/web/src/pages/agents/ScheduledNow.test.tsx
  - src/control_center/web/src/pages/LocalAgents.tsx
checks:
  - grep -q "export function ScheduledNow" src/control_center/web/src/pages/agents/ScheduledNow.tsx
  - grep -q "<ScheduledNow />" src/control_center/web/src/pages/LocalAgents.tsx
  - grep -q "scheduled work running now" src/control_center/web/src/pages/agents/ScheduledNow.test.tsx
---
# Jobs: show scheduled work that is running now

## Goal
"Working now" covers the job queue. Scheduled work, such as the daily brief or a backup, runs outside
the queue and shows nowhere on Jobs.

## Read only these
- `sed -n 1,60p src/control_center/web/src/pages/LocalAgents.tsx` (imports, and `Attention`, the
  pattern for a section that is there only when it has rows)
- `sed -n 47,88p src/control_center/web/src/pages/LocalAgents.tsx` (`Glance`)
- `sed -n 1,30p src/control_center/web/src/pages/agents/LiveWidget.test.tsx` (test pattern)
- `grep -n "^class Job(" -A 16 src/control_center/contract/status.py` (the fields)

## Do
1. Create `src/control_center/web/src/pages/agents/ScheduledNow.tsx` with one exported component, `ScheduledNow()`. It calls `useSchedule()`
   from `../../api/queries`, keeps the jobs whose `last_run.status === "in_progress"` and shows them
   in a `Section` titled "Scheduled work" as a `RowList`: `id` and `title` from the job (`name`),
   `meta` its `when`, `status` its `last_run`, `href` `"/schedule"`. Every row on this page opens
   something, so `href` is never null.
   While loading, on an error, or with no such job it returns `null`: Jobs must never show an error
   for this section. Show only those fields.
2. LocalAgents.tsx: render `<ScheduledNow />` right after the "Working now" section, before
   `<Attention …/>`.
3. Create `src/control_center/web/src/pages/agents/ScheduledNow.test.tsx`, rendering `<ScheduledNow />` alone:
   `"scheduled work running now shows and opens Schedule"` (one running job and one finished one:
   only the running one shows, and its link goes to /schedule), `"no scheduled work running shows
   nothing"`, and `"a schedule that cannot be read shows nothing"` (no handler, which answers 404).

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Copy the patterns of the files
  you read exactly and keep components small (60 lines and complexity 10 at most). The checks here
  only confirm the pieces exist; the reviewer runs the web checks.
- TypeScript strict, no `any`. Prettier style: 2-space indent, double quotes, trailing commas,
  100-column lines. Every file starts with a `/** @file … */` comment and every exported function
  has a `/** … */` comment.
- Made-up values in tests.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
