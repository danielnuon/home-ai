---
id: rmb1-brain-dropped-backends
kind: refactor
priority: 63
steps: 100
minutes: 50
data_class: public
gates: [phase2-validated]
depends_on: [rmw1-brain-dropped-pages]
allowed_paths:
  - src/control_center/
  - tests/control_center/
  - tests/vulture_allowlist.py
  - docs/STATUS.md
checks:
  - python -m pytest -q -x tests/control_center
  - ruff check src tests
  - mypy src
---
# Pivot Phase 3 cleanup 4: remove the server side of the dropped Brain pages

## Goal
The web pages for Work, WorkItem, Directory, Contacts, Live, Voice, OfflinePack, Spend,
Library, Docs, DocReader and Maintenance were deleted in the previous task. Remove their API
routes, page-state rows and mock backends. Keep everything the kept pages use.

## How to find them
1. `grep -n '"/work\|"/directory\|"/contacts\|"/live\|"/voice\|"/offline\|"/spend\|"/library\|"/docs\|"/maintenance' src/control_center/build.py src/control_center/routes/*.py`
2. For each route path found: delete the route function and, if nothing else uses them, its
   contract models and backend methods. Before deleting a model, method or fixture,
   `grep -rn "<name>" src/control_center` and keep it when any kept route uses it.
3. `build.py`: delete the rows for the deleted pages. `tests/control_center/test_page_sources.py`:
   delete the same rows from `EXPECTED`.
4. Delete tests whose only subject is a deleted route.
5. Regenerate nothing by hand: leave `web/src/api/schema.d.ts` for Claude (`make generated`
   needs Node).
6. `docs/STATUS.md` "3. Tune and remove": add "dropped pages' API removed".

## Rules
Delete; do not change a kept route's behaviour. If in doubt whether code is used by a kept
page, keep it and list it at the end of your final message.
