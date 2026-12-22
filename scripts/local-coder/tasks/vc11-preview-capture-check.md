---
id: vc11-preview-capture-check
kind: fix
risk: R1
priority: 11
steps: 30
minutes: 20
data_class: public
depends_on: [vc4-preview-pairs]
allowed_paths:
  - src/control_center/web/src/preview/vault.ts
checks:
  - grep -q 'function checkArea' src/control_center/web/src/preview/vault.ts
  - grep -q 'Area class mismatch' src/control_center/web/src/preview/vault.ts
---
# Browser preview: split the capture checks

## Finding
`eslint` fails on src/control_center/web/src/preview/vault.ts: `capture` has a complexity of 12 and the limit is 10.

## Goal
Add a private function above `capture`, with a one-line `/** ... */` comment:

`function checkArea(slug: string, cls: Cls): void`

It finds the area once (`const area = AREAS.find((a) => a.slug === slug);`), throws `refused("No such area.")` when there is none and `refused("Area class mismatch.")` when `area.cls !== cls`. In `capture`, replace the three lines that check `AREAS` and `areaInfo` with `checkArea(area, cls);`, in the same place, before the empty-text check. Change nothing else. Node is not installed in your sandbox, so you cannot run the web checks; the reviewer runs them.

## Read only these
- `sed -n 1,30p src/control_center/web/src/preview/vault.ts`
- `sed -n '/POST .capture/,$p' src/control_center/web/src/preview/vault.ts`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
