---
id: sp4-brain-reads-speed
kind: feature
risk: R1
priority: 32
steps: 60
minutes: 35
data_class: public
allowed_paths:
  - src/control_center/backends/local_queue_runs.py
  - tests/control_center/test_sp4_run_speed.py
checks:
  - python -m pytest -q tests/control_center/test_sp4_run_speed.py tests/control_center/test_local_queue_runs.py
  - ruff check src/control_center/backends/local_queue_runs.py tests/control_center/test_sp4_run_speed.py
  - ruff format --check src/control_center/backends/local_queue_runs.py tests/control_center/test_sp4_run_speed.py
  - pydoclint src/control_center/backends/local_queue_runs.py
---
# Brain reads a running job's writing speed

## Goal
The queue's export for one job attempt gains a top-level `tokens_per_second`. `QueueRun` already has
the field `tokens_per_second: float | None`. Fill it, treating the file as outside input like every
other field.

## Read only these
- `sed -n 55,57p src/control_center/backends/local_queue_runs.py` (`_maybe_int`) and `sed -n 106,124p src/control_center/backends/local_queue_runs.py` (`parse_run`)
- `sed -n 1,70p tests/control_center/test_local_queue_runs.py` (imports and the sample export)

## Do
1. Add `_speed(value: Any) -> float | None` next to `_maybe_int`: the value as a float when it is an
   int or float, not a bool, finite, above 0 and at most 1000; otherwise None. A JSON integer too
   large for a float gives None and never raises.
2. `parse_run` passes `tokens_per_second=_speed(data.get("tokens_per_second"))`.

## Edge cases (as tests, in the new file)
- 41.5 and the int 40 are kept; 1000 is kept;
- missing key (an export from before this change): None, and the run still parses;
- `true`, `"41"`, `0`, `-1`, `1000.1`, `NaN`, `Infinity`, `[]`, `{}` and `10**400`: None, and every
  other field still parses;
- through `read_run`, from a file on disk holding the literal `NaN`: None.

## Do not
Change the contract, the export's version check or any other field.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
