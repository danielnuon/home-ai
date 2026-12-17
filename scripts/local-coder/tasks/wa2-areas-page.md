---
id: wa2-areas-page
kind: feature
priority: 53
steps: 100
minutes: 45
data_class: public
depends_on: [wa1-vault-queries]
allowed_paths:
  - src/control_center/web/src/pages/Areas.tsx
  - src/control_center/web/src/pages/Areas.test.tsx
  - src/control_center/web/src/routes.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Areas.tsx').read_text(); [s.index(n) for n in ('useAreas','export default function Areas','QueryState','/areas/')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Areas.test.tsx').read_text(); assert s.count('test(') >= 4"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/routes.tsx').read_text(); s.index('route(\"/areas\", \"Areas\"')"
---
# Brain: the Areas page

## Goal
Spec v2 §8.1: Areas shows one card per area from the vault's rollups. Write
`src/control_center/web/src/pages/Areas.tsx`, its test, and add the route.

## Read only these
- `sed -n 1,60p src/control_center/web/src/pages/LocalAgents.tsx` and `sed -n 150,217p src/control_center/web/src/pages/LocalAgents.tsx`
  (page structure: `Page`, `Section`, `QueryState`, `RowList`).
- `grep -n "export interface\|export type\|export function" src/control_center/web/src/components/Rows.tsx` and
  `grep -n "Row\b" -A14 src/control_center/web/src/api/schema.d.ts | head -30` (the `Row` shape).
- `sed -n 1,60p src/control_center/web/src/pages/LocalAgents.test.tsx` (test pattern: `fakeServer`, `renderPage`).
- `sed -n 80,100p src/control_center/web/src/routes.tsx` (route list).
- `grep -n "useAreas" -A3 src/control_center/web/src/api/queries.ts` and `grep -n "AreaCard\|AreasOverview" -A16
  src/control_center/web/src/api/schema.d.ts | head -40`.

## What to write
- Page title "Areas", subtitle "Your vault, by area. Read-only here; edit notes in your
  editor." One row per area (link to `/areas/<slug>`): title the area name; a meta line
  built by an exported helper `areaLine(card)` -> e.g. "2 open · 1 overdue · 1 due soon ·
  1 waiting" (leave out zero counts; "Nothing open" when all are zero); a status label of
  "problem"/"Overdue" when overdue > 0, else "neutral" with the class name ("Internal",
  "Public", "Restricted").
- When `problems > 0`, a line "N notes have front matter Brain can't read; they are left
  out until fixed."
- Route: `route("/areas", "Areas", <a lucide icon such as LayoutGrid>, () =>
  import("./pages/Areas"))` placed right after the Today route.
- Tests (4+): renders each area's name and link; `areaLine` for zero and mixed counts; the
  problems line shows only when problems > 0; no button on the page (read-only).

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
