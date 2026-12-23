---
id: mh1-next-step
kind: feature
risk: R2
priority: 7
steps: 50
minutes: 35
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
Write the bodies of `red_stretch` and `next_step` in scripts/local-coder/main_heal.py, exactly as their docstrings say, rule by rule and in that order. Import `work_plan` inside `next_step`. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_mh1_next_step.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use ids like "a" * 40. A helper builds a case with `first`, `head` and `step`.
- `red_stretch`: red, red, green gives two ids, oldest first; red, pending, red gives one; green or pending first gives (); all red gives all.
- Green: "close" with a case of any step, "wait" without.
- Pending: no case gives "watch"; step "waiting" with another head gives "watch", also when overdue; with the same head "wait", and "park" when overdue; step "rerun" gives "wait", and "park" when overdue; "fix" and "parked" give "wait", also when overdue.
- Red: no case, step "waiting", and another `first` with each of the other steps give "rerun", also when `allowed` is False. Steps "fix" and "parked" with the same `first` give "wait", also with a new head. Step "rerun": ["lint"] and ["test", "lint"] give "fix"; [] and ["lint", "motion (1/8)"] give "park"; `allowed` False gives "park".

## Read only these
- `sed -n '/^def red_stretch(/,/^def fix_item(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^STEPS/,/^class Tools/p' scripts/local-coder/main_heal.py`
- `grep -n '^CI_JOBS' -A4 scripts/local-coder/work_plan.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
