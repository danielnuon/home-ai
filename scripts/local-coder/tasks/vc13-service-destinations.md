---
id: vc13-service-destinations
kind: fix
risk: R1
priority: 10
steps: 60
minutes: 25
data_class: public
depends_on: [vc1t-first-capture]
allowed_paths:
  - src/aiplatform/aivault/service.py
  - tests/aiplatform/test_capture_catalog.py
checks:
  - python -m pytest -q tests/aiplatform/test_capture_catalog.py tests/aiplatform/test_aivault_service.py tests/aiplatform/test_aivault_main.py
  - ruff check src/aiplatform/aivault/service.py tests/aiplatform/test_capture_catalog.py
  - ruff format --check src/aiplatform/aivault/service.py tests/aiplatform/test_capture_catalog.py
  - mypy --follow-imports=silent src/aiplatform/aivault/service.py
  - pydoclint src/aiplatform/aivault/service.py
---
# Vault service: list where a capture may go

## Findings
- `brain.areas` lists only areas that already hold a note. On a new vault it returns none, so Capture has nowhere to save the first note.
- tests/aiplatform/test_capture_catalog.py expects public areas as destinations too. The vault layout (spec v2 section 7.1) has a `captures` folder only for the internal class, so a capture into a public area is always refused. A destination that can't be used must not be listed.

## Goal
1. In src/aiplatform/aivault/service.py change only `brain_areas` (and the import below). Its answer gets one more key, `"destinations"`: a list of `{"slug": slug, "name": name, "cls": cls.name.lower()}`, sorted by name, for each entry of `AREAS` whose class is in `BRAIN_CLASSES` and whose folders include captures: `"captures" in SUBDIRS[cls]`. Import `SUBDIRS` from `aiplatform.vault.layout`. Build the list from `AREAS` and `SUBDIRS` alone, never from notes or rollups. Do not change `areas`, `problems`, `updated`, any other method or who may call the op. Say in the method's docstring that it also lists the areas a capture may go to, whether or not they hold a note.
2. In tests/aiplatform/test_capture_catalog.py:
   - Replace the body of `_nonrestricted_areas` with the literal expected list, in this order: `("career", "Career", "internal")`, `("family-admin", "Family admin", "internal")`, `("home-yard", "Home and yard", "internal")`, `("vehicles", "Vehicles", "internal")`. Rename it `_capture_areas` and fix its docstring and the callers' docstrings.
   - In `test_destinations_include_all_nonrestricted_areas` use `strict=True`.
   - In `_setup_vault` create only the folders each class really has: loop over `SUBDIRS[cls]`, not the literal tuple.
   - In `test_no_extra_destinations_after_refresh` capture into `home-yard` with class `internal`, and assert that the capture's `ok` is true and `slug_set` is not empty.
   - Add a test: a capture with class `public` into `side-projects` is refused, and no destination has class `public`.

## Read only these
- `sed -n '/^from aiplatform.vault/p;/^AREAS/,/^BRAIN_CLASSES/p' src/aiplatform/aivault/service.py`
- `sed -n '/def brain_areas(/,/def brain_area(/p' src/aiplatform/aivault/service.py`
- `sed -n 25,40p src/aiplatform/vault/layout.py`
- `cat tests/aiplatform/test_capture_catalog.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
