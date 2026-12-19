---
id: bp3a-bench-run-set
kind: feature
priority: 26
steps: 50
minutes: 25
data_class: public
replaces: [bp3-bench-runner]
allowed_paths:
  - scripts/local-coder/bench_parallel.py
  - tests/aiplatform/test_bench_run_set.py
checks:
  - python -m pytest -q tests/aiplatform/test_bench_run_set.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_run_set.py
  - ruff format --check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_run_set.py
---
# Parallel-agent benchmark: write `run_set`

## Goal
R-64, first half of the split bp3. Write only the body of `run_set` in
`scripts/local-coder/bench_parallel.py` as its docstring says. Leave `main` and `_not_written`
alone (task bp3b writes `main`). Create the new file `tests/aiplatform/test_bench_run_set.py`
with 5 tests. No test starts a process: `launch` and `rss` are plain functions.

## Read only these
- `sed -n 150,185p scripts/local-coder/bench_parallel.py` (`run_set`).

## Do
1. `run_set`: record `start = time.monotonic()`, take a first `rss()` sample, start a
   `threading.Thread` that loops `while not done.wait(every_s): peak = max(peak, rss())`
   (`done` is a `threading.Event`; guard `peak` with a lock or keep it in a list), run
   `pool.map(launch, specs)` in `ThreadPoolExecutor(max_workers=streams)`, then set `done`, join
   the thread, take one last sample, and return `(list(results), time.monotonic() - start,
   peak)`. Raise `ValueError` when `streams < 1` (the docstring already says so; do not edit any docstring).
   Add `import threading`, `import time` and `from concurrent.futures import ThreadPoolExecutor`
   at the top in sorted order. Remove only the two stub lines in `run_set`.
2. Run `ruff format` on both files.

## Tests to write
Load the module by path:
```python
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)
```
1. `run_set` returns results in spec order (launch returns `{"spec": s}`) and a wall time over 0.
2. With `streams=2` and 4 specs whose `launch` sleeps 0.05 s while counting concurrent calls
   under a `threading.Lock`, the most at once is exactly 2.
3. `streams=1`: the most at once is 1.
4. Peak memory is the largest `rss()` value: a fake that returns 1, 5, 3, 3, 3, ... (an
   iterator, then 3 forever) with `every_s=0.01` and launches that sleep 0.05 s gives 5.
5. `streams=0` raises `ValueError`.
Give every test a one-line docstring and `-> None`.

## Do not
Edit `tests/aiplatform/test_pivot_contracts.py` or any docstring. Change `main`, other functions, constants or other files.

## Done when
Every command under `checks` passes.
