---
id: ju9-usage-never-raises
kind: fix
risk: R1
priority: 12
steps: 45
minutes: 30
data_class: public
depends_on: [ju3-run-result]
allowed_paths:
  - scripts/local-coder/job_usage.py
  - tests/aiplatform/test_ju9_usage_never_raises.py
checks:
  - python -m pytest -q tests/aiplatform/test_ju9_usage_never_raises.py tests/aiplatform/test_ju1_shim_totals.py tests/aiplatform/test_ju2_attempt_usage.py
  - ruff check scripts/local-coder/job_usage.py tests/aiplatform/test_ju9_usage_never_raises.py
  - ruff format --check scripts/local-coder/job_usage.py tests/aiplatform/test_ju9_usage_never_raises.py
  - mypy --follow-imports=silent scripts/local-coder/job_usage.py
---
# A bad usage line must never stop run.py writing its result

## Goal
`run.py` calls `job_usage.usage_for_run(log)` while it builds `result.json`. If that raises, no result is written, and the queue sees "run.py gave no result". Python's `int()` raises ValueError on a digit string longer than 4,300 characters, and `parse_shim_line` calls `int()` on every number. So one oversized shim line kills the whole result.

Fix `usage_for_run` in scripts/local-coder/job_usage.py:
1. Catch `ValueError` from `local_usage(lines)` and return `local_usage(())` instead, which is `{"calls": 0, "tokens_in": None, "cached_tokens": None, "tokens_out": None}`.
2. Its docstring wrongly lists `Raises: OSError`, but the function catches OSError. Remove that Raises section and say in the summary that it never raises.

Create tests/aiplatform/test_ju9_usage_never_raises.py. Load the module the way tests/aiplatform/test_ju2_attempt_usage.py does. Add these tests:
- A log in tmp_path with one valid shim line, then one whose prompt has 5,000 digits. `usage_for_run` returns the empty result above.
- A log with only valid lines gives the same totals as `local_usage` on those lines.
- A missing path gives the empty result.

Use the exact shim line format from `bench_parallel.SHIM_LINE`.

## Read only these
- `sed -n 67,97p scripts/local-coder/job_usage.py`
- `grep -n "SHIM_LINE = " -A6 scripts/local-coder/bench_parallel.py`
- `sed -n 1,30p tests/aiplatform/test_ju2_attempt_usage.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
