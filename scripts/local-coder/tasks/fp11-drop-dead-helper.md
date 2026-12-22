---
id: fp11-drop-dead-helper
kind: fix
risk: R1
priority: 25
steps: 45
minutes: 30
data_class: public
depends_on: [fp10-preserve-autonomy]
allowed_paths:
  - scripts/local-coder/planner_replay.py
checks:
  - python -m pytest -q tests/aiplatform/test_fp1_planner_comparison.py tests/aiplatform/test_fp2_autonomy_window.py
  - ruff check scripts/local-coder/planner_replay.py
  - ruff format --check scripts/local-coder/planner_replay.py
---
# Remove an unused helper from the planner replay checks

## Goal
Nothing calls `_sessions_overlap` in scripts/local-coder/planner_replay.py: `autonomous` does its own check. Delete the function. Also correct the module docstring, which says the module has a single function: it has `planner_result` and `autonomous`. Change nothing else.

## Read only these
- `sed -n 1,12p scripts/local-coder/planner_replay.py`
- `grep -n "^def \|_sessions_overlap" scripts/local-coder/planner_replay.py`, then only the lines of `_sessions_overlap`

## Done when
Every check passes in /work, and `grep -c _sessions_overlap scripts/local-coder/planner_replay.py` prints 0.
