---
id: wv1-vault-route-tests
kind: test
priority: 51
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/control_center/test_vault_routes.py
checks:
  - python -m pytest -q tests/control_center/test_vault_routes.py tests/control_center/test_page_sources.py
  - ruff check tests/control_center/test_vault_routes.py
  - ruff format --check tests/control_center/test_vault_routes.py
---
# Brain vault API: route tests

## Goal
Spec v2 §8.1: Brain's Areas, note view, Today's vault section and Capture. The routes, the
contract and a mock backend are written (by Claude). Write tests in a NEW file
`tests/control_center/test_vault_routes.py`. Change nothing under `src/`.

## Read only these
- `sed -n 1,60p src/control_center/routes/vault.py` (5 routes, under the `/api/v1` prefix).
- `sed -n 1,40p src/control_center/contract/vault.py` then `grep -n "class " -A12
  src/control_center/contract/vault.py` (the shapes).
- `sed -n 1,60p src/control_center/backends/mock/vault.py` (the mock data: areas home-yard,
  vehicles, side-projects; notes; relative dates).
- `sed -n 1,40p tests/control_center/conftest.py` (the `client` fixture sets the CSRF header,
  and `make_config`).
- `sed -n 222,236p tests/control_center/test_local_queue.py` (how to build a live Brain:
  `dataclasses.replace(make_config(dev_identity=False, owner_login="owner@example.com"),
  data="live")`, with header `{"Tailscale-User-Login": "owner@example.com"}`).

## Tests (about 10; one-line docstring, `-> None`)
Mock Brain (`client` fixture):
1. GET `/api/v1/areas`: 3 areas sorted by name ("Home and yard", "Side projects", "Vehicles");
   home-yard has open_projects 2, overdue 1, waiting 1.
2. GET `/api/v1/areas/home-yard`: overdue holds `projects/roof-repair.md`; waiting holds
   `projects/gutters.md` with its next action as detail.
3. GET `/api/v1/areas/nowhere` answers 404.
4. GET `/api/v1/notes/internal/projects/roof-repair.md`: title "Roof repair", `front["status"]`
   "active", body starts with "# Roof repair".
5. GET `/api/v1/notes/internal/missing.md` answers 404; GET
   `/api/v1/notes/restricted/x.md` answers 403 or 401 (step-up needed; assert `>= 400` and the
   status is not 200 or 404).
6. GET `/api/v1/vault-today`: overdue has the roof repair; due_soon has the garden planner.
7. POST `/api/v1/capture` `{"area": "vehicles", "text": "Oil change soon"}` returns rel
   starting with "captures/" and cls "internal"; the note can then be read back.
8. POST capture with cls "restricted", an empty text, an area "Bad Area", or a 10,001
   character text answers 422.
9. POST capture with an unknown area "nowhere" answers 4xx (refused), not 200.
Live Brain:
10. GET `/api/v1/areas` and POST `/api/v1/capture` answer 404 with `json()["error"] ==
    "not_built"`, and `/api/v1/build` lists `/areas` and `/capture` as `not_built`.
Run `ruff format` on the file before finishing.
