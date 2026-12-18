---
id: bp2-bench-choose
kind: feature
priority: 25
steps: 50
minutes: 25
data_class: public
depends_on: [bp1-bench-summarize]
allowed_paths:
  - scripts/local-coder/bench_parallel.py
  - tests/aiplatform/test_bench_choose.py
checks:
  - python -m pytest -q tests/aiplatform/test_bench_choose.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_choose.py
  - ruff format --check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_choose.py
---
# Parallel-agent benchmark: write `choose_streams`

## Goal
R-64. Write the body of `choose_streams` in `scripts/local-coder/bench_parallel.py` exactly as
its docstring says. Leave `run_set`, `main` and `_not_written` alone. Create the new file
`tests/aiplatform/test_bench_choose.py` with about 8 tests including one Hypothesis property.

## Read only these
- `sed -n 85,112p scripts/local-coder/bench_parallel.py` (`choose_streams` and `GAIN` is at
  line 28: `GAIN = 1.15`).

## Rules
- Do not change docstrings, signatures or constants. Remove only the two stub lines.
- Walk `sorted(by_count)`. `base = passed of the smallest count`. For each next count `n` after
  current `c`: move to `n` only if `by_count[n]["aggregate_tps"] >= GAIN *
  by_count[c]["aggregate_tps"]` and `by_count[n]["passed"] >= base - 1`; otherwise stop.

## Loading the module
Load it by path as `tests/aiplatform/test_bench_parallel.py` does (`sed -n 1,12p` of it).
Helper for tests: `def fig(tps: float, passed: int) -> dict: return {"aggregate_tps": tps,
"passed": passed}`.

## Tests to write
1. `{2: fig(50, 6)}` gives 2.
2. `{2: fig(50, 6), 3: fig(58, 6), 4: fig(70, 6)}` gives 4 (58 >= 1.15 * 50 = 57.5, and
   70 >= 1.15 * 58 = 66.7).
3. `{2: fig(50, 6), 3: fig(57, 6), 4: fig(90, 6)}` gives 2 (stops at the first failure even
   though 4 would pass against 3).
4. Exactly at the gain: `{2: fig(100, 6), 3: fig(115, 6)}` gives 3.
5. Pass rate drop: `{2: fig(50, 6), 3: fig(80, 4)}` gives 2; `{2: fig(50, 6), 3: fig(80, 5)}`
   gives 3.
6. Unordered keys `{4: fig(70, 6), 2: fig(50, 6), 3: fig(58, 6)}` give the same as test 2.
7. `{}` raises `ValueError`.
8. Hypothesis (`@settings(max_examples=200)`): for dicts with keys from `st.sets(st.integers(1,
   8), min_size=1)` and values `fig(st.floats(1, 500), st.integers(0, 10))`, the result is a key
   of the dict, and the result is the smallest key whenever every other count's tps is below
   `GAIN` times the smallest key's.

Give every test a one-line docstring and `-> None`. Run `ruff format` on both files at the end.

## Do not
Change any other file.

## Done when
Every command under `checks` passes.
