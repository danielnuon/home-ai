---
id: bp3-bench-runner
kind: feature
priority: 26
steps: 70
minutes: 40
data_class: public
depends_on: [bp2-bench-choose]
allowed_paths:
  - scripts/local-coder/bench_parallel.py
  - tests/aiplatform/test_bench_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_bench_runner.py tests/aiplatform/test_bench_parallel.py tests/aiplatform/test_bench_choose.py tests/aiplatform/test_pivot_contracts.py
  - ruff check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_runner.py
  - ruff format --check scripts/local-coder/bench_parallel.py tests/aiplatform/test_bench_runner.py
---
# Parallel-agent benchmark: write `run_set` and `main`

## Goal
R-64. Write the bodies of `run_set` and `main` in `scripts/local-coder/bench_parallel.py` as
their docstrings and the module docstring say, then delete `_not_written` (no stub is left).
Create the new file `tests/aiplatform/test_bench_runner.py` with about 8 tests. No test starts a
real process: `launch` and `rss` are passed in, and `main` is tested with `subprocess.run`
monkeypatched.

## Read only these
- `sed -n 1,16p scripts/local-coder/bench_parallel.py` (usage) and `sed -n 110,170p` of it.

## Do
1. `run_set`: record `start = time.monotonic()`, take a first `rss()` sample, start a
   `threading.Thread` that loops `while not done.wait(every_s): peak = max(peak, rss())`
   (`done` is a `threading.Event`; guard `peak` with a lock or keep it in a list), run
   `pool.map(launch, specs)` in `ThreadPoolExecutor(max_workers=streams)`, then set `done`, join
   the thread, take one last sample, and return `(list(results), time.monotonic() - start,
   peak)`. Raise `ValueError` when `streams < 1` (add a `Raises:` section).
2. `main(argv)`: `argparse` with subcommands `run` and `choose`.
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
3. Run `ruff format` on both files.

## Tests to write
1. `run_set` runs all specs and returns results in spec order (launch returns `{"spec": s}`).
2. With `streams=2` and 4 specs whose `launch` sleeps 0.05 s while counting concurrent calls,
   at most 2 run at once and at least 2 did run at once.
3. `streams=1` runs one at a time.
4. Peak memory is the largest `rss()` value seen (a fake whose values go 1, 5, 3, ... with
   `every_s=0.01` and launches that sleep 0.05 s returns 5 or more).
5. `streams=0` raises `ValueError`.
6. `main(["run", ...])` with `subprocess.run` monkeypatched (a fake returning
   `SimpleNamespace(stdout='{"task_dir": "<tmp>/t1"}', returncode=0)` for run.py and
   `SimpleNamespace(stdout="2048\n", returncode=0)` for ps) where `<tmp>/t1/result.json` is a
   Submitted result and `<tmp>/t1/model-server.log` has one shim line: the `--out` file gets one
   JSON line with `streams` 2, `runs` 1, `passed` 1.
7. A run whose stdout has no `task_dir` counts as a run that did not pass.
8. `main(["choose", "--out", f])` with lines for streams 2 (tps 50, passed 6) and 3 (tps 60,
   passed 6) prints `3`; read it with `capsys`.

Use the shim line `"shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, think 300
answer 120 in 5100 ms, streams 2, stop finished"`. Load the module by path as
`tests/aiplatform/test_bench_parallel.py` does (`sed -n 1,12p` of it). Give every test a
one-line docstring and `-> None`.

## Do not
Change `parse_shim_line`, `summarize`, `choose_streams`, constants or any other file.

## Done when
Every command under `checks` passes and `grep -n _not_written scripts/local-coder/bench_parallel.py`
prints nothing.
