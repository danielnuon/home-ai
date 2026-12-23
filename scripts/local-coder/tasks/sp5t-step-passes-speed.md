---
id: sp5t-step-passes-speed
kind: test
risk: R0
priority: 3
steps: 40
minutes: 25
data_class: public
allowed_paths:
  - tests/aiplatform/test_sp5_step_passes_speed.py
checks:
  - python -m pytest -q tests/aiplatform/test_sp5_step_passes_speed.py
  - ruff check tests/aiplatform/test_sp5_step_passes_speed.py
  - ruff format --check tests/aiplatform/test_sp5_step_passes_speed.py
---
# Test that a recorded step keeps its speed

## Finding from review
`Timeline.step` hands `tokens_per_second` to `step_line`, but no test covers it: replacing the
passed value with None keeps every test green. The runner records speeds only through this method.

## Read only these
- `grep -n -A32 "^class Timeline" scripts/local-coder/timeline.py` and
  `grep -n -A22 "    def step(" scripts/local-coder/timeline.py`
- `sed -n 1,30p tests/aiplatform/test_sp2b_speed_in_export.py` (how tests load the module)

## Do
Create tests/aiplatform/test_sp5_step_passes_speed.py. It starts with a comment or docstring saying
what it is for, and every test has a docstring. Write to a file under `tmp_path` with a real
`Timeline`, and read it back with `timeline.read`:
- `step(..., tokens_per_second=41.5)`: the line on disk holds 41.5;
- `step(...)` without a speed: the line on disk has no `tokens_per_second` key.

## Do not
Change any existing file.

## Done when
Every check above passes in /work. Change only the listed path. Then submit.
