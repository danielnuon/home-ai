---
id: wa6-today-vault
kind: feature
priority: 57
steps: 100
minutes: 45
data_class: public
depends_on: [wa5-capture-page]
allowed_paths:
  - src/control_center/web/src/pages/today/VaultSection.tsx
  - src/control_center/web/src/pages/today/VaultSection.test.tsx
  - src/control_center/web/src/pages/Today.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/today/VaultSection.tsx').read_text(); [s.index(n) for n in ('useVaultToday','export function VaultSection','itemRow')]"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/today/VaultSection.test.tsx').read_text(); assert s.count('test(') >= 3"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Today.tsx').read_text(); s.index('<VaultSection')"
---
# Brain: Today's vault section

## Goal
Spec v2 §8.1: Today shows what's due and overdue and what's waiting on others, across areas.
Write `src/control_center/web/src/pages/today/VaultSection.tsx`, its test, and render it on Today.

## Read only these
- `grep -n "export function itemRow" -A20 src/control_center/web/src/pages/AreaDetail.tsx` (reuse `itemRow`; import
  it from "../AreaDetail").
- `sed -n 95,125p src/control_center/web/src/pages/Today.tsx` (the NeedsYou section, the pattern to follow) and
  `grep -n "<NeedsYou" -B3 -A3 src/control_center/web/src/pages/Today.tsx` (where to place yours: right after it).
- `sed -n 1,30p src/control_center/web/src/pages/AreaDetail.test.tsx` (test pattern).

## What to write
- `VaultSection()` calls `useVaultToday()`. While loading or on ANY error (including the
  404 "not_built" of an installed Brain before the vault service exists) it renders nothing
  (`return null`): Today must never show an error panel for this section. With data, a
  `Section` titled "Due and waiting" (`to="/areas"`) with groups "Overdue", "Due soon",
  "Waiting on others", each hidden when empty; when all are empty render nothing.
- Tests (3+): renders the three groups from data; renders nothing on a 404 not_built answer;
  renders nothing when every list is empty.

## Rules for web tasks
- The sandbox has no Node: you cannot run vitest, tsc or eslint. Write carefully, copy the
  patterns of the example files exactly, and keep each file small. Claude runs the web checks
  in review. The checks here only confirm the pieces exist.
- TypeScript strict; no `any`; named exports for helpers, `export default` for the page.
- Prettier style: 2-space indent, double quotes, trailing commas, 100-column lines.
- Every file starts with a `/** @file ... */` comment like the example files.
- Never add a control that edits or deletes a note: the vault is read-only in Brain except
  Capture.
