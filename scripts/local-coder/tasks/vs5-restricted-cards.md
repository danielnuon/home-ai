---
id: vs5-restricted-cards
kind: fix
risk: R2
priority: 20
steps: 60
minutes: 40
data_class: public
depends_on: [vs4-rollup-format]
allowed_paths:
  - tests/aiplatform/test_aivault_service.py
  - tests/aiplatform/test_aivault_restricted_brain.py
  - tests/control_center/test_vault_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_aivault_service.py tests/aiplatform/test_aivault_restricted_brain.py tests/aiplatform/test_aivault_step_up.py tests/control_center/test_vault_client.py
  - ruff check tests/aiplatform/test_aivault_service.py tests/aiplatform/test_aivault_restricted_brain.py tests/control_center/test_vault_client.py
  - ruff format --check tests/aiplatform/test_aivault_service.py tests/aiplatform/test_aivault_restricted_brain.py tests/control_center/test_vault_client.py
---
# Restricted areas: repair the client test and close the test gaps

## Findings from review
The service code is right and must not change. The tests are not finished:
1. `test_reads_validate_as_the_contract_models` in test_vault_client.py fails. It expects only the two
   open areas, but the service now also sends three locked restricted cards.
2. The docstring of `test_brain_never_sees_restricted` is 101 characters, one over the limit.
3. No test checks the name on a restricted card or on an opened restricted area, or its slug. Emptying
   any of them breaks nothing.
4. `test_brain_areas_locked_no_grant` loops over the restricted cards without checking there are any.
5. `test_brain_note_public_never_calls_redeemer` reads a note that does not exist.

## Read only these
- `grep -n "^def test_" tests/aiplatform/test_aivault_restricted_brain.py`, then the tests named below
- `sed -n 17,43p tests/aiplatform/test_aivault_restricted_brain.py`
- `sed -n 1,52p tests/control_center/test_vault_client.py`
- `sed -n 49,53p tests/aiplatform/test_aivault_service.py`
- `grep -n -A14 "^AREAS" src/aiplatform/aivault/service.py`

## Do
1. test_vault_client.py, `test_reads_validate_as_the_contract_models`: expect exactly `home-yard`,
   `side-projects`, `finances`, `rental` and `health`. Then check that the areas with `locked` true are
   exactly the last three, that each has `cls == "restricted"`, zero in all five counts and
   `last_activity` None. Change its docstring to say restricted areas come back locked. Keep every
   other line of the test.
2. test_aivault_service.py: shorten that one docstring to at most 100 characters in the line. Change
   nothing else in this file.
3. test_aivault_restricted_brain.py:
   - `test_brain_areas_locked_no_grant`: check the restricted slugs are exactly `finances`, `health`
     and `rental`, and each card's `name` equals `AREAS[slug][0]` (import `AREAS`).
   - `test_brain_area_finances_no_proof`: also check the answer's `slug` is `finances` and its `name`
     equals `AREAS["finances"][0]`.
   - `test_brain_note_public_never_calls_redeemer`: write a public note `projects/site.md` with
     `_note("project", "side-projects", "Site", status="active")` before `refresh()`, send a `proof`
     with the request, and check the answer is ok with title `Site`, and still no redeemer call.
   - New test: with `svc.killed = lambda: True` set after a good proof, `brain.note` for the
     restricted note, `brain.area` for `finances` and the `finances` card are all locked again
     (`step_up_required` twice, then `locked` true with zero counts).

## Boundaries
Only the three test files. If a check shows the service is wrong, stop and say so in your last message.

## Done when
Every check above passes in /work. Then submit.
