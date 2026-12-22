---
id: oc13t-sample-spacing
kind: tests
risk: R0
priority: 8
steps: 45
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_queue_sample_spacing.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_sample_spacing.py
  - ruff check tests/aiplatform/test_queue_sample_spacing.py
  - ruff format --check tests/aiplatform/test_queue_sample_spacing.py
---
# Test the spacing and line format of queue occupancy samples

## Goal
Two mistakes in the queue's occupancy sampling would pass today's tests: writing records without a newline, and adding the two clock values instead of subtracting them. Create `tests/aiplatform/test_queue_sample_spacing.py` to catch both. Change no other file; the code already works.

## Read only these
- `cat tests/aiplatform/test_queue_sampling_clock.py` (copy its way of faking the clock, the pool and `collect`)
- `sed -n 1,36p tests/aiplatform/test_queue_occupancy_log.py`

## Do
1. `test_two_samples_are_two_lines`: make a real queue in tmp_path. Call `tq._log_occupancy(q, 0, [])` then `tq._log_occupancy(q, 1, [])`. Read `occupancy.jsonl`, split it with `splitlines()`, and assert there are exactly 2 lines, that each parses with `json.loads`, and that their `running` values are 0 and 1.
2. `test_samples_are_a_minute_apart_when_the_clock_starts_high`: same setup as test_occupancy_sample_after_boot_with_finite_clock, but the clock returns `[1000.0, 1001.0, 1059.9, 1060.0]`. The spy must see exactly the clock call counts `[1, 4]`.

## Done when
Every check passes in /work.
