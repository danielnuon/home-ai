---
id: hh11t-closed-states
kind: tests
risk: R0
priority: 12
steps: 30
minutes: 20
data_class: public
allowed_paths:
  - tests/aiplatform/test_hh11_closed_states.py
checks:
  - python -m pytest -q tests/aiplatform/test_hh11_closed_states.py
  - ruff check tests/aiplatform/test_hh11_closed_states.py
  - ruff format --check tests/aiplatform/test_hh11_closed_states.py
---
# Test that a closed heal case stays closed

## Goal
scripts/local-coder/heal_history.py is right, but no test notices if "healed" or "not_reproduced"
stops counting as closed, or if a signature of only spaces is accepted.

## Read only these
- `sed -n 1,16p tests/aiplatform/test_hh10_heal_share.py` (how to load the module)
- `grep -n -A8 "^def case_state\|^def repeated\|^def _is_terminal" scripts/local-coder/heal_history.py`

## Do
Create tests/aiplatform/test_hh11_closed_states.py:
1. Parametrize over these event lists, each with source "ci". `case_state` must raise ValueError:
   - ["fix_merged", "park"]
   - ["not_reproduced", "park"]
   - ["park", "fix_merged"]
   - ["rerun_green", "fix_merged"]
2. `case_state("install", ["fix_merged", "install_ok", "park"])` raises ValueError.
3. `repeated([(sig, when)], "boom", when)` raises ValueError for `sig` in "", " " and "\t\n", where
   `when = datetime(2026, 1, 2, tzinfo=UTC)`.
4. The same call with `sig` "boom" returns True, and with "other" returns False.

## Do not
Change heal_history.py or any other test.

## Done when
Every check passes in /work.
