---
id: lv7b-scheduled-now-tests
kind: fix
risk: R0
priority: 36
steps: 40
minutes: 25
data_class: public
depends_on: [lv7-scheduled-now, lv6b-watch-waits]
allowed_paths:
  - src/control_center/web/src/pages/agents/ScheduledNow.test.tsx
checks:
  - test "$(grep -c '"GET /api/v1/schedule"' src/control_center/web/src/pages/agents/ScheduledNow.test.tsx)" = 2
  - test "$(grep -c 'sent.some' src/control_center/web/src/pages/agents/ScheduledNow.test.tsx)" = 2
  - "! grep -q 'status: \"ok\"' src/control_center/web/src/pages/agents/ScheduledNow.test.tsx"
---
# The scheduled work tests must reach the page

## Findings from review
- `fakeServer` needs the whole path. `"GET /schedule"` never matches, so the page gets a 404: the
  first test fails, and the second passes without testing anything.
- The two "shows nothing" tests pass while the page is still loading.
- `"ok"` is not a status Brain has; a finished job's status is `"healthy"`.

## Read only these
- `sed -n 1,71p src/control_center/web/src/pages/agents/ScheduledNow.test.tsx`
- `sed -n 12,60p src/control_center/web/src/test/render.tsx` (`fakeServer` returns the requests sent)

## Do
1. Use `"GET /api/v1/schedule"` in both `fakeServer` calls that answer the schedule.
2. Change every `status: "ok"` to `status: "healthy"`.
3. In each "shows nothing" test, keep what `fakeServer` returns as `sent`, and before the assertion
   wait for the request: `await waitFor(() => expect(sent.some((r) => r.path === "/api/v1/schedule")).toBe(true));`
   Then check with `screen.queryByRole` inside `waitFor`, as now.

The sandbox has no Node: you cannot run vitest. The reviewer runs it.

## Done when
Every check above passes in /work. Change only the listed path. Then submit.
