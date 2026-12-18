---
id: bp1-bench-summarize
kind: feature
priority: 24
steps: 50
minutes: 25
data_class: public
allowed_paths:
  - scripts/local-coder/bench_parallel.py
  - tests/aiplatform/test_bench_parallel.py
checks:
  - python -m pytest -q tests/aiplatform/test_bench_parallel.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_parallel.py
  - ruff format --check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_parallel.py
---
# Parallel-agent benchmark: write `parse_shim_line` and `summarize`

## Goal
R-64 measures 2, 3 and 4 parallel coding-agent runs. Write the bodies of `parse_shim_line` and
`summarize` in `scripts/local-coder/bench_parallel.py` exactly as their docstrings say. Leave
`choose_streams`, `run_set`, `main` and `_not_written` alone (tasks bp2 and bp3 write them).
Create `tests/aiplatform/test_bench_parallel.py` with about 9 tests.

## Read only these
- `sed -n 1,110p scripts/local-coder/bench_parallel.py`.

## Rules
- Do not change docstrings, signatures or constants (pinned by
  `tests/aiplatform/test_pivot_contracts.py`). Remove only the `_ = (...)` and `_not_written(...)`
  lines inside the two functions you write.
- `summarize` reads `results` and `calls` once each (they may be generators): `list(...)` first.
- Raise `ValueError` when `wall_s <= 0`, before anything else.

## Loading the module in tests
```python
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)

LINE = (
    "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, think 300"
    " answer 120 in 5100 ms, streams 2, stop finished"
)
```

## Tests to write
1. `parse_shim_line(LINE)` equals `{"run": "ab12", "prompt": 9000, "cached": 8000, "prefill":
   1000, "prefill_ms": 450, "think": 300, "answer": 120, "decode_ms": 5100, "streams": 2,
   "stop": "finished"}` and every number is an `int`.
2. A line with a timestamp prefix (`"12:00:01 " + LINE`) parses the same.
3. `"shim: unparsed reply"`, `""` and a line with `streams x` give `None`.
4. `summarize` with two results (one `{"exit_status": "Submitted", "outside_allowed_paths": []}`,
   one `{"exit_status": "LimitsExceeded", "outside_allowed_paths": []}`), two calls
   (think 300 answer 120 prefill 1000; think 0 answer 80 prefill 50), `wall_s=100`,
   `peak_rss_bytes=21_400_000_000` gives `runs` 2, `passed` 1, `generated` 500,
   `aggregate_tps` 5.0, `prefill_tokens` 1050, `peak_rss_gb` 21.4, `wall_s` 100.
5. A Submitted run that touched an outside path (`["README.md"]`) does not pass.
6. A result missing `outside_allowed_paths` but Submitted passes (treat missing as empty).
7. `wall_s=0` and `wall_s=-1` raise `ValueError`.
8. Generators for `results` and `calls` give the same figures as lists.
9. No calls gives `generated` 0 and `aggregate_tps` 0.0.

Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.

## Do not
Change any other file.

## Done when
Every command under `checks` passes.
