---
id: ad9b-pick
kind: feature
risk: R2
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad9a-directed]
allowed_paths:
  - scripts/local-coder/directed.py
  - tests/aiplatform/test_ad9b_pick.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad9b_pick.py tests/aiplatform/test_ad9a_directed.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/directed.py tests/aiplatform/test_ad9b_pick.py
  - ruff format --check scripts/local-coder/directed.py tests/aiplatform/test_ad9b_pick.py
  - mypy --follow-imports=silent scripts/local-coder/directed.py
  - pydoclint scripts/local-coder/directed.py
---
# Queue: Atlas's work goes behind and uses one worker

## Goal
In scripts/local-coder/directed.py write the body of `pick` exactly as its docstring says. It is the last stub: delete `_not_written` and the NoReturn import.

## Tests
Create tests/aiplatform/test_ad9b_pick.py:
Import directed as tests/aiplatform/test_ad9a_directed.py does, and use `lambda ready, running, free: list(ready)[:free]` for `choose`.
- Four workers, all free, five other tasks and two directed ones ready: three others and the first directed one, in that order.
- The same with a directed task running and three free: three others.
- One other task, two directed, four free: the other one and one directed.
- Two workers: a directed task starts only when fewer others are ready than workers are free.
- free 0 or less gives [] and `choose` isn't called.
- `choose` never sees a directed task in its first argument, and gets the whole `running`.
- The lists passed in are unchanged.

## Read only these
- `sed -n '1,/^def _not/p;/^def directed/,/^def missing/p;/^def pick/,$p' scripts/local-coder/directed.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
