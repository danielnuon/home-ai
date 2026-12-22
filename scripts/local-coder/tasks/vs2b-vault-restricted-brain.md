---
id: vs2b-vault-restricted-brain
kind: feature
priority: 31
steps: 100
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_aivault_restricted_brain.py
  - tests/aiplatform/test_aivault_service.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_restricted_brain.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_aivault_step_up.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_aivault_restricted_brain.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_aivault_restricted_brain.py
  - mypy src/aiplatform/aivault/service.py
---
# Vault service: restricted areas and notes for Brain after the passkey

## Goal
Change three Brain handlers in `src/aiplatform/aivault/service.py` so restricted areas and
notes reach Brain only through `self.stepped_up(...)`. Change nothing else in the file. Create
`tests/aiplatform/test_aivault_restricted_brain.py` with about 9 tests.

In `tests/aiplatform/test_aivault_service.py`, change only `test_brain_never_sees_restricted`
(it predates this task): it must now check that restricted areas show in `brain.areas` as
locked cards with no counts, titles or text, and that no restricted note title or text ("Secret"
content) appears anywhere in the JSON without a step-up. Don't touch any other test there.

## Read only these
- `sed -n 40,70p src/aiplatform/aivault/service.py` (AREAS, BRAIN_CLASSES, LISTS).
- `sed -n 100,160p src/aiplatform/aivault/service.py` (`_cls`, `_read`, `_add`).
- `sed -n 240,300p src/aiplatform/aivault/service.py` (`_rollup`, `stepped_up`).
- `sed -n 334,410p src/aiplatform/aivault/service.py` (`_merged`, `brain_areas`, `brain_area`, `brain_note`).
- `sed -n 1,60p tests/aiplatform/test_aivault_service.py` (the `vault` fixture to copy).

## Exactly what to change
1. **`brain_note`.** If `request.get("cls") == "restricted"`, then
   `cls = _cls(request, (*BRAIN_CLASSES, DataClass.RESTRICTED))` only when
   `self.stepped_up(request.get("proof"))` is true; otherwise
   `raise Refusal("step_up_required", "Restricted notes need your passkey.")`. For any other
   `cls` keep `cls = _cls(request, BRAIN_CLASSES)` and never call `stepped_up`. The rest of the
   method stays as it is.
2. **`brain_area`.** When `area in AREAS and AREAS[area][1] not in BRAIN_CLASSES`:
   if `not self.stepped_up(request.get("proof"))`, raise the same `step_up_required` refusal as
   today. Otherwise read `areas, _ = self._rollup(DataClass.RESTRICTED)`; if `area` is not in it
   (or its value is not a dict) raise `Refusal("not_found", "No such area.")`; else build
   `lists = {name: [] for name in (*LISTS, "_last")}`, call
   `_add(lists, areas[area], DataClass.RESTRICTED, area)`, and return the same shape as the
   public/internal branch with `"cls": "restricted"`. Public and internal areas keep their
   current path unchanged.
3. **`brain_areas`.** After the existing cards are built, add one card for every slug in
   `AREAS` whose class is `DataClass.RESTRICTED`, in `AREAS` order:
   - If `self.stepped_up(None)` is true (a live grant; this never spends a proof): counts from
     the restricted rollup (`self._rollup(DataClass.RESTRICTED)` with `_add` as above; an area
     missing from the rollup gets all zero counts), `"last_activity"` as for the other cards,
     `"locked": False`.
   - Otherwise: every count `0`, `"last_activity": None`, `"locked": True`.
   Each restricted card has `"slug"`, `"name"` (from AREAS), `"cls": "restricted"`, and every
   name in `LISTS` as a count. Do not add a `"locked"` key to the existing cards. Restricted
   cards never change `"problems"` or `"updated"`.
4. `brain_today` and `_merged` do not change: restricted items never appear on Today.

## Tests to write
Copy the `vault` fixture from `test_aivault_service.py` (it puts a restricted project
`projects/taxes.md` in area `finances`, title "Secret tax plan"). Build the service with
`redeem_view_proof=lambda p: p == "good"` and a `clock` list as in `test_aivault_step_up.py`.
1. `brain.note` for `cls="restricted"` with no proof -> `step_up_required`.
2. With `proof="bad"` -> `step_up_required`; with `proof="good"` -> ok and the title.
3. After a good proof, a second restricted note read with no proof is ok (grant).
4. Reading a `public` note never calls the redeemer (use a redeemer that records calls).
5. `brain.area` `finances` without proof -> `step_up_required`; with `"good"` -> ok,
   `cls == "restricted"`, and the project is in `open_projects`.
6. `brain.area` `health` (restricted, no notes) with a grant -> `not_found`.
7. `brain.areas` without a grant: the restricted cards are locked, all counts 0, and
   "Secret" appears nowhere in `json.dumps(answer)`.
8. `brain.areas` with a live grant: `finances` is unlocked with `open_projects == 1`.
9. `brain.today` never contains "Secret", with or without a grant.
10. After the clock passes `VIEW_GRANT_S`, `brain.areas` is locked again.
Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.
