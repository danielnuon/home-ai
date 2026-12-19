---
id: bp3b-bench-main
kind: feature
priority: 27
steps: 60
minutes: 30
data_class: public
replaces: [bp3-bench-runner]
depends_on: [bp3a-bench-run-set]
allowed_paths:
  - scripts/local-coder/bench_parallel.py
  - tests/aiplatform/test_bench_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_bench_main.py tests/aiplatform/test_bench_run_set.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_main.py
  - ruff format --check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_main.py
---
# Parallel-agent benchmark: write `main`

## Goal
R-64, second half of the split bp3. `run_set` is written (bp3a). Write the body of `main` in
`scripts/local-coder/bench_parallel.py` as its docstring and the module docstring say, then
delete `_not_written` (no stub is left). Create the new file
`tests/aiplatform/test_bench_main.py` with 3 tests. Write `main` with small helper functions
(`_launch`, `_rss`, `_calls`) so each stays short.

## Read only these
- `sed -n 1,16p scripts/local-coder/bench_parallel.py` (usage) and `sed -n 180,200p` of it.
- Signatures you call (do not read them): `parse_shim_line(line) -> dict | None`,
  `summarize(results, calls, wall_s, peak_rss_bytes) -> dict`, `choose_streams(by_count) ->
  int`, `run_set(specs, streams, launch, rss, every_s=5.0) -> (results, wall_s, peak)`.

## Do
1. `main(argv)`: `argparse` with subcommands `run` and `choose`.
   - `run`: `--streams` (int, required), `--repo` (required), `--base` (default `origin/main`),
     `--worker-pid` (int, required), `--out` (Path, required), `--python` (default
     `str(Path.home() / "home-ai/local-coder/.venv/bin/python")`), and positional `specs`
     (one or more). `launch(spec)` runs `subprocess.run([python, str(Path(__file__).with_name(
     "run.py")), "--repo", repo, "--base", base, "--spec", spec], capture_output=True,
     text=True, check=False)`, finds `"task_dir": "<path>"` in its stdout with
     `re.search(r'"task_dir": "([^"]+)"', out)`, and returns `json.loads` of
     `<task_dir>/result.json` (or `{"exit_status": "no result", "task_dir": None}` when no
     match). `rss()` runs `["ps", "-o", "rss=", "-p", str(pid)]` and returns
     `int(stdout.strip() or 0) * 1024`. After `run_set`, collect calls: for each result with a
     `task_dir`, every `parse_shim_line` of `<task_dir>/model-server.log` lines that is not
     None (skip a missing file). Append `json.dumps({"streams": n, **summarize(...)})` plus a
     newline to `--out`, and print the same JSON.
   - `choose`: `--out` (Path, required). Read every JSON line, key by `"streams"` (a later line
     for the same count wins), print `choose_streams(...)`.
   Add `import argparse`, `import json`, `import subprocess`, `import sys` and
   `from pathlib import Path` as needed, sorted.
2. Run `ruff format` on both files.

## Tests to write
Load the module by path as `sed -n 1,10p tests/aiplatform/test_bench_run_set.py` does. Shim line:
`"shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, think 300 answer 120 in 5100
ms, streams 2, stop finished"`.
1. `main(["run", "--streams", "2", "--repo", "r", "--worker-pid", "1", "--out", str(out),
   "s1.md"])` with `bench.subprocess.run` monkeypatched (returns
   `SimpleNamespace(stdout='{"task_dir": "<tmp>/t1"}', returncode=0)` for the run.py call and
   `SimpleNamespace(stdout="2048\n", returncode=0)` for `ps`; tell them apart by `"ps"` being
   the first argument), where `<tmp>/t1/result.json` is
   `{"exit_status": "Submitted", "outside_allowed_paths": []}` and `<tmp>/t1/model-server.log`
   holds the shim line: `out` gets one JSON line with `streams` 2, `runs` 1, `passed` 1,
   `generated` 420.
2. A run whose stdout has no `task_dir` gives `passed` 0 and `runs` 1.
3. `main(["choose", "--out", str(f)])` with lines for streams 2 (`aggregate_tps` 50, `passed`
   6) and 3 (`aggregate_tps` 60, `passed` 6) prints `3` (read with `capsys`).
Give every test a one-line docstring and `-> None`.

## Do not
Change `parse_shim_line`, `summarize`, `choose_streams`, `run_set`, constants or other files.

## Done when
Every command under `checks` passes and `grep -n _not_written scripts/local-coder/bench_parallel.py`
prints nothing.
