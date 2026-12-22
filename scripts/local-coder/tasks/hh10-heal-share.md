---
id: hh10-heal-share
kind: fix
risk: R1
priority: 20
steps: 45
minutes: 30
data_class: public
depends_on: [hh9-duration-type]
allowed_paths:
  - scripts/local-coder/heal_history.py
  - tests/aiplatform/test_hh10_heal_share.py
  - tests/aiplatform/test_hh4_heal_metrics.py
checks:
  - python -m pytest -q tests/aiplatform/test_hh1_lineage_repairs.py tests/aiplatform/test_hh2_recurrence.py tests/aiplatform/test_hh3_heal_outcomes.py tests/aiplatform/test_hh4_heal_metrics.py tests/aiplatform/test_hh10_heal_share.py
  - ruff check scripts/local-coder/heal_history.py tests/aiplatform/test_hh10_heal_share.py
  - ruff format --check scripts/local-coder/heal_history.py tests/aiplatform/test_hh10_heal_share.py
---
# Report a zero healed share, and refuse a boolean duration

## Goal
Two defects in `heal_metrics` in scripts/local-coder/heal_history.py:
- Five parked cases and none healed gives `healed_share` None. It must be 0.0, or total failure looks like missing data.
- `("a", "healed", 1, True)` is accepted as one second. It must raise ValueError.

## Read only these
- `grep -n "def _validate_seconds\|healed_share" scripts/local-coder/heal_history.py`, then only the lines around each match
- `grep -n -A5 "def test_terminal_share_none" tests/aiplatform/test_hh4_heal_metrics.py`

## Do
1. In `_validate_seconds`, refuse a bool as well as a non-int.
2. In `heal_metrics`, let `closed = healed + flaky + parked`. `healed_share` is `healed / closed` when `closed > 0`, else None. Say so in the docstring.
3. Create tests/aiplatform/test_hh10_heal_share.py (load the module as test_hh4_heal_metrics.py does): five parked rows give 0.0; one flaky row gives 0.0; one healed and three parked give 0.25; only open, awaiting_install and not_reproduced rows give None; no rows give None; a healed row with True and one with False each raise ValueError.
4. In tests/aiplatform/test_hh4_heal_metrics.py, `test_terminal_share_none` has a flaky row, which is a closed case. Change that row's state to `not_reproduced` and keep its None assertion.

## Done when
Every check passes in /work.
