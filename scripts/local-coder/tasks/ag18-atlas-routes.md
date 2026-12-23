---
id: ag18-atlas-routes
kind: feature
risk: R2
priority: 70
steps: 80
minutes: 50
data_class: public
depends_on: [ag17-brain-suggestions]
allowed_paths:
  - src/control_center/routes/atlas.py
  - src/control_center/app.py
  - src/control_center/routes/__init__.py
  - src/control_center/page_sources.py
  - src/control_center/build.py
  - tests/control_center/test_ag18_atlas_routes.py
checks:
  - python -m pytest -q tests/control_center/test_ag18_atlas_routes.py tests/control_center/test_page_sources.py tests/control_center/test_page_source_labels.py
  - ruff check src/control_center/routes/atlas.py src/control_center/app.py src/control_center/routes/__init__.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_ag18_atlas_routes.py
  - ruff format --check src/control_center/routes/atlas.py src/control_center/app.py src/control_center/routes/__init__.py src/control_center/page_sources.py src/control_center/build.py tests/control_center/test_ag18_atlas_routes.py
  - mypy --follow-imports=silent src/control_center/routes/atlas.py src/control_center/app.py src/control_center/routes/__init__.py src/control_center/page_sources.py src/control_center/build.py
  - pydoclint src/control_center/routes/atlas.py src/control_center/app.py src/control_center/routes/__init__.py src/control_center/page_sources.py src/control_center/build.py
---
# Brain server: routes for Atlas's suggestions

## Goal
Create src/control_center/routes/atlas.py, with a docstring that says approving is the Owner's tap and the gate still decides.
1. `GET /atlas/suggestions` answers `backends.vault.suggestions()`. `GET /atlas/changes` answers `backends.vault.atlas_changes()`.
2. `POST /atlas/suggestions/{suggestion}/approve` (status 204): `approval = backends.vault.approve_suggestion(suggestion)`; when it isn't empty, `backends.gate.decide(approval, ApprovalDecision(decision="approve"), step_up)`. It takes `step_up: StepUp = None`. The change itself is made by the vault service about 10 seconds later, not here.
3. `POST /atlas/suggestions/{suggestion}/dismiss` (204) with `DismissSuggestion`. `POST /atlas/pause` (204) with `PauseAtlas`.
4. `suggestion: SuggestionId` in both paths, so a malformed id answers 422.
5. Add `"atlas"` to `ROUTE_MODULES` in src/control_center/page_sources.py and to wherever src/control_center/app.py lists the routers, and one label per new method to `SOURCE_LABELS`, in alphabetical place: `vault.approve_suggestion` "approving Atlas's suggestions", `vault.atlas_changes` "what Atlas changed", `vault.dismiss_suggestion` "dismissing Atlas's suggestions", `vault.pause_atlas` "pausing Atlas", `vault.suggestions` "Atlas's suggestions".
6. In src/control_center/app.py, `watch_vault` also names `"atlas"` in `backends.bus.changed(...)`, so an open page notices when the change has been made.
7. src/control_center/build.py: an `Area` after `/capture`: path `/atlas`, name `What Atlas did`, phase `Proactive Atlas (spec v2 15)`, note "The changes Atlas made with your approval, each with its undo.", api `("/atlas",)`, `private=True`, and not cleared: the reviewer clears it once the page is checked.

## Tests
Create tests/control_center/test_ag18_atlas_routes.py with the `client` fixture of tests/control_center/test_vault_routes.py.
- The mock world: list, approve (204), listed under changes, undone through `/api/v1/vault-changes/<change>/undo`.
- With `approve_suggestion` patched to answer `ap_1`: `gate.decide` gets `ap_1`, an approve decision and the `X-Step-Up` header. With `""` it isn't called. With `approve_suggestion` raising RefusedError it isn't called either.
- `x` and `sug-20260102-030405-A1B2C3` answer 422 on both POST routes; `answer: "always"` and `paused: "maybe"` answer 422.
- Dismiss and pause answer 204 with an empty body.
- Every POST without the CSRF header is refused as for the other routes.
- On the live Brain `/api/v1/atlas/suggestions` answers 404 `not_built` while the area isn't cleared (copy `_live` from tests/control_center/test_vault_routes.py).
The reviewer regenerates `schema.d.ts`; your sandbox has no Node.

## Read only these
- `cat src/control_center/routes/vault.py`
- `grep -n 'vault' src/control_center/app.py src/control_center/page_sources.py src/control_center/routes/__init__.py`
- `grep -n '"/capture"' -B3 -A8 src/control_center/build.py`
- `grep -n 'class ApprovalDecision' -A10 src/control_center/contract/gate.py`
- `sed -n 1,30p tests/control_center/test_vault_routes.py`
- `grep -n 'def _live' -A28 tests/control_center/test_vault_routes.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. The docstrings are the contract: follow them exactly, and never change one, a method's included. No network, no new packages, only made-up values. Never put a note's title, path or text in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
