---
id: sp2b-speed-in-export
replaces: [sp2-speed-in-export]
kind: feature
risk: R1
priority: 32
steps: 100
minutes: 55
data_class: public
allowed_paths:
  - scripts/local-coder/timeline.py
  - scripts/local-coder/run_export.py
  - tests/aiplatform/test_sp2b_speed_in_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_sp2b_speed_in_export.py tests/aiplatform/test_local_queue_timeline.py
  - ruff check scripts/local-coder/timeline.py scripts/local-coder/run_export.py tests/aiplatform/test_sp2b_speed_in_export.py
  - ruff format --check scripts/local-coder/timeline.py scripts/local-coder/run_export.py tests/aiplatform/test_sp2b_speed_in_export.py
---
# Carry each step's writing speed from the timeline to Brain's export

## Goal
A job's timeline line gains the speed of the step's answer, and the export for Brain gains the speed
of the newest step, so the Live deck can show it. The export is an allowlist: the value is checked
as a number there and nothing else is let through.

## Read only these
- `sed -n 64,94p scripts/local-coder/timeline.py` (`step_line`) and `sed -n 163,172p scripts/local-coder/timeline.py` (`Timeline.step`)
- `sed -n 84,87p scripts/local-coder/run_export.py` (`_int`) and `sed -n 139,158p scripts/local-coder/run_export.py` (`run_view`)
- `sed -n 1,60p tests/aiplatform/test_local_queue_timeline.py` (imports and helpers)

## Do
1. timeline.py: `step_line` and `Timeline.step` take one more keyword argument,
   `tokens_per_second: float | None = None`. `step_line` adds the key `"tokens_per_second"` to
   the line only when the value is not None, so a line written without a speed has exactly the keys
   it has today. An existing test pins those keys: it must pass unchanged. `step_line` now has six
   arguments; put `# noqa: PLR0913 one step's fields` on its `def` line.
2. run_export.py: add `_speed(value: Any) -> float | None`: the value as a float when it is an int or
   float, not a bool, finite, above 0 and at most 1000; otherwise None.
3. run_export.py: `run_view` adds the top-level key `"tokens_per_second"`: `_speed` of the newest
   line in `body` that is not a `final` line, or None when there is no such line. An invalid newest
   value gives None; do not look at older lines. `export_step` stays as it is.

## Edge cases (as tests, in the new file)
- `step_line` without a speed has no `tokens_per_second` key; with 41.5 it has it;
- a step written with 41.5 exports 41.5; two steps: the newer one's value;
- a closing `final` line after the last step does not hide the step's speed;
- no steps: None; a line without the key (an old timeline): None;
- newest None after an older 40.0: None;
- each of `True`, `"41"`, `0`, `-3`, `1000.1`, `float("nan")`, `float("inf")`, `[]`: None;
- 1000 and the int 40 pass;
- `write_json` accepts the view for a NaN speed (it refuses NaN, so the check must have dropped it);
- a restricted job's file is still not exported.

## Do not
Change the export's version number, any other field, run.py or any existing test file.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
