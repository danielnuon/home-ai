---
id: ad13nt-rule-gaps
kind: test
risk: R1
priority: 24
steps: 45
minutes: 35
data_class: public
allowed_paths:
  - tests/aiplatform/test_ad13_rule_gaps.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad13_rule_gaps.py
  - ruff check tests/aiplatform/test_ad13_rule_gaps.py
  - ruff format --check tests/aiplatform/test_ad13_rule_gaps.py
---
# Prove four rules for Atlas's work that no test holds

## Goal
Each rule below can be removed today without a failing test. Create tests/aiplatform/test_ad13_rule_gaps.py with these tests. Import the modules and build rows the way tests/aiplatform/test_ad9b_pick.py and tests/aiplatform/test_ad11_integrator_check.py do.

1. `directed.pick` with exactly 3 workers, 3 free, three ordinary tasks and one task "atlas-1-a" ready: it returns the first two ordinary tasks and then "atlas-1-a". The same with 2 workers, 2 free and two ordinary tasks: only the two ordinary ones.
2. `supervise` while the queue drains for a restart (the phase "restart"): a ready task "atlas-1-a" that is short enough is not started, and an ordinary short one is. Follow a test that already drains: `grep -n "drain" tests/aiplatform/*.py | head -20`.
3. `local_review._trusted_frontier(tmp_path)` with a valid as_is line for "atlas-1-a" and, on a later line, the single byte 0xff: the result is `{}`.
4. `integrator._review_snapshot` raises ValueError with the text "invalid work item" when one row that isn't approved has `work_item` set to " atlas-1" (a space in front), and again when it is "".

## Read only these
- `sed -n 1,60p tests/aiplatform/test_ad9b_pick.py`
- `sed -n 1,90p tests/aiplatform/test_ad11_integrator_check.py`
- `grep -n "def _trusted_frontier" -A 25 scripts/local-coder/local_review.py`

## Edge cases and verification
Use made-up ids and temporary folders. Each test has a one-line docstring and would fail if its rule were removed.

## Boundaries
Only the listed file. Don't change the code or other tests. No network, no real queue folder.

## Done when
The three checks pass.
