---
id: jq1-jobs-kind-persona
kind: feature
priority: 43
steps: 70
minutes: 35
data_class: public
allowed_paths:
  - src/control_center/web/src/pages/LocalAgents.tsx
  - src/control_center/web/src/pages/LocalAgents.test.tsx
checks:
  - grep -q "export function jobLabel" src/control_center/web/src/pages/LocalAgents.tsx
  - grep -q "jobLabel" src/control_center/web/src/pages/LocalAgents.test.tsx
---
# Jobs page: show a task's job kind and persona

## Goal
Each `QueueTask` now has `job` (`"code" | "draft" | "triage" | "summarize"`) and `persona`
(`string | null`). Show them in the muted line under each task on the Jobs page. Node is not
installed in your sandbox, so you cannot run the web tests. Write carefully, and Claude runs
them in review.

## Read only these
- `sed -n 40,80p src/control_center/web/src/pages/LocalAgents.tsx`. That range holds the `join`
  helper, the `META` table, `taskMeta` and `toRow`.
- `grep -n "taskMeta" src/control_center/web/src/pages/LocalAgents.test.tsx`, then read about
  20 lines around the first match, to see how tests build a task.

## Change
1. Add, just above `taskMeta`:
```tsx
/** "Draft · as arc-1-blueprint" for a non-code job or one with a persona; "" for a plain code job. */
export function jobLabel(task: QueueTask): string {
  const kind = task.job === "code" ? null : task.job.charAt(0).toUpperCase() + task.job.slice(1);
  return join(kind, task.persona && `as ${task.persona}`);
}
```
2. Change `taskMeta` so that it puts the label first when there is one:
```tsx
export function taskMeta(task: QueueTask): string {
  const line = META[task.state](task, `attempt ${task.attempts} of ${task.max_attempts}`);
  return join(jobLabel(task), line);
}
```
3. In `LocalAgents.test.tsx`, add 4 tests next to the existing `taskMeta` tests. Copy how they
   build a task, and pass `job` and `persona` explicitly:
   - A code job with no persona gives `jobLabel` `""`, and `taskMeta` is unchanged.
   - `job: "draft"` with no persona gives `"Draft"`.
   - `job: "code"` with `persona: "eng-1-bolt"` gives `"as eng-1-bolt"`.
   - `job: "triage"` with `persona: "x"` puts `"Triage · as x · "` at the start of `taskMeta`.
If the test file builds tasks with a helper whose type lacks `job` and `persona`, add
`job: "code", persona: null` to that helper's defaults.
