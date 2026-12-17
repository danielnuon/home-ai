---
id: wa3-area-detail
kind: feature
priority: 54
steps: 100
minutes: 45
data_class: public
depends_on: [wa2-areas-page]
allowed_paths:
  - src/control_center/web/src/pages/AreaDetail.tsx
  - src/control_center/web/src/pages/AreaDetail.test.tsx
  - src/control_center/web/src/routes.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/AreaDetail.tsx').read_text(); [s.index(n) for n in ('useArea(','useParams','export default function AreaDetail','/notes/','export function itemRow')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/AreaDetail.test.tsx').read_text(); assert s.count('test(') >= 4"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/routes.tsx').read_text(); s.index('\"/areas/:slug\"')"
---
# Brain: one area opened

## Goal
Spec v2 §8.1: opening an area shows its projects and tasks. Write
`src/control_center/web/src/pages/AreaDetail.tsx`, its test, and a route `/areas/:slug` (not in the nav).

## Read only these
- `sed -n 1,80p src/control_center/web/src/pages/Areas.tsx` (the Areas page you build on) and
  `sed -n 1,40p src/control_center/web/src/pages/Areas.test.tsx`.
- `grep -n "inNav: false" -B2 -A2 src/control_center/web/src/routes.tsx | head -20` and `grep -n "useParams" -r
  src/control_center/web/src/pages | head -3` (route params pattern).
- `grep -n "AreaDetail\|VaultItem" -A16 src/control_center/web/src/api/schema.d.ts | head -40`.

## What to write
- Page title = the area's name; sections in this order, each hidden when empty: "Overdue",
  "Due soon", "Obligations", "Waiting on others", "Open projects". When all are empty:
  "Nothing open in this area."
- An exported `itemRow(item: VaultItem): Row`: title = item.title; meta = detail and the due
  date ("due 20 Dec") joined by " · "; link to `/notes/<cls>/<rel>` where a `#L<n>` suffix
  in rel is dropped from the link (a checklist task links to its note).
- Route `/areas/:slug` with `{ inNav: false }`, next to the `/areas` route.
- Tests (4+): sections in order; empty-area text; `itemRow` link for a note and for a
  `#L7` task; a 404 from the server shows the QueryState error (copy how other tests do it).

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
