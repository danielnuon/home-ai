---
id: mh1-next-step
kind: feature
risk: R2
priority: 7
steps: 45
minutes: 30
data_class: public
gates: [done:hl5-limits-ok]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh1_next_step.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh1_next_step.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh1_next_step.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh1_next_step.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: what to do next

## Goal
Write the body of `next_step` in scripts/local-coder/main_heal.py, exactly as its docstring says, rule by rule and in that order. Import `work_plan` inside the function. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_mh1_next_step.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use ids like "a" * 40. A helper builds a case with `first`, `head`, `step` and `tries`.
- No case, and a case with another `first`, give "rerun", also when `allowed` is False.
- Steps "fix" and "parked" give "wait", also when the head moved.
- Step "rerun": every commit in `factory` gives "revert"; one commit outside with jobs ["lint"] gives "fix"; with [] or ["lint", "motion"] gives "park"; `allowed` False gives "park".
- Step "revert" with the same head: "success" gives "merge"; "pending", "missing" and "" give "wait"; "failure" gives "fix" with ["test"] and "park" with ["motion"]; tries 3 gives "park" even with "success".
- Step "revert" with a new head outside `factory`: "fix" or "park" by the jobs, and never "merge", even with "success".

## Read only these
- `sed -n '/^def next_step(/,/^def fix_item(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^MAX_TRIES/,/^Git/p' scripts/local-coder/main_heal.py`
- `grep -n '^CI_JOBS' -A4 scripts/local-coder/work_plan.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
