---
id: rmw1-brain-dropped-pages
kind: refactor
priority: 62
steps: 100
minutes: 50
data_class: public
gates: [phase2-validated]
depends_on: [rmp2-frozen-packages]
allowed_paths:
  - src/control_center/web/src/
  - docs/STATUS.md
checks:
  - test ! -e src/control_center/web/src/pages/Work.tsx
  - test ! -e src/control_center/web/src/pages/Live.tsx
  - test ! -e src/control_center/web/src/pages/Directory.tsx
  - "! grep -n 'pages/\\(Work\|WorkItem\|Directory\|Contacts\|Live\|Voice\|OfflinePack\|Spend\|Library\|Docs\|DocReader\|Maintenance\\)\"' src/control_center/web/src/routes.tsx"
---
# Pivot Phase 3 cleanup 3: delete the Brain pages the pivot dropped

## Goal
Spec v2 §8.1 removed these pages from navigation; now delete their code. Node is not in your
sandbox, so you cannot run the web checks: Claude runs tsc, vitest and eslint in review.
Work carefully and delete only what is listed.

## Delete (in `src/control_center/web/src/pages/`)
`Work.tsx`, `Work.test.tsx`, `WorkItem.tsx`, `WorkItem.test.tsx`, `Directory.tsx`,
`Directory.test.tsx`, `Contacts.tsx`, `Contacts.test.tsx`, the `contacts/` folder, `Live.tsx`,
`Live.test.tsx`, `Voice.tsx`, the `voice/` folder, `OfflinePack.tsx`, `Spend.tsx`, the `spend/`
folder, `Library.tsx`, `Docs.tsx`, `DocReader.tsx`, `Maintenance.tsx`, the `maintenance/`
folder. Also the critical-decision log page, if one exists: find it with
`grep -n "decision-log" src/control_center/web/src/routes.tsx` (NOT `Decisions.tsx`, which stays).

KEEP: `Schedule.tsx`, `Setup.tsx`, `setup/`, `Decisions.tsx`, `Personas.tsx`, every other page.

## Then fix the references
1. `routes.tsx`: remove the `route(...)` entries for the deleted pages and any icon import
   left unused.
2. `grep -rln "Work\b\|WorkItem\|Directory\|Contacts\|/live\|Voice\|OfflinePack\|Spend\|Library\|DocReader\|Maintenance" src/control_center/web/src --include=*.ts --include=*.tsx`:
   in shared tests (`accounts.test.tsx`, `ops-pages.test.tsx`, `shell-pages.test.tsx` and any
   other), delete only the test cases and imports for deleted pages. In shell code (More page,
   banners, phone tabs, search), remove links to deleted routes.
3. Leave `api/schema.d.ts`, `preview/` data and the Python backends alone (a later task).
4. `docs/STATUS.md` "3. Tune and remove": add "dropped Brain pages deleted".
