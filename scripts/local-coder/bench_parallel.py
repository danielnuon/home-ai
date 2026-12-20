"""Measure 2, 3 and 4 parallel coding-agent runs on the same tasks, to set the stream count (R-64).

Spec 8.8.5 sets the batch stream count from agent workloads, not chat probes. This script runs
one fixed set of replay task specs through ``run.py`` at each stream count (the queue paused, the
worker's ``batch_streams`` set to the same count), then reports per count: aggregate decode
tok/s, wall time for the whole set, the worker's peak memory and how many tasks passed.

Pure parts first (queue tasks bp1, bp2); the runner that starts ``run.py`` and samples memory is
queue task bp3. Nothing here talks to the model itself. One invocation measures one stream count
and appends its figures as a JSON line, because the worker is restarted with
``--batch-streams N`` between counts (by the operator, not this script)::

    bench_parallel.py run --streams 3 --repo R --base B --worker-pid P --out bench.jsonl S1.md ...
    bench_parallel.py choose --out bench.jsonl
"""

import argparse
import json
import math
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

SHIM_LINE = re.compile(
    r"shim: call (?P<run>\S+) prompt (?P<prompt>\d+) cached (?P<cached>\d+)"
    r" prefill (?P<prefill>\d+) in (?P<prefill_ms>\d+) ms, think (?P<think>\d+)"
    r" answer (?P<answer>\d+) in (?P<decode_ms>\d+) ms, streams (?P<streams>\d+),"
    r" stop (?P<stop>\S+)"
)
"""One line the worker shim writes per worker call (``worker_shim.py``, R-65)."""
GAIN = 1.15
"""A stream count must beat the count below it by this factor in aggregate tok/s (8.8.5)."""


def _launch(
    python: Path,
    repo: str,
    base: str,
    spec: str,
) -> dict[str, Any]:
    """Run ``run.py`` for one spec and return its result.json dict.

    Args:
        python: Path to the Python interpreter.
        repo: Repository name.
        base: Base branch.
        spec: Spec file path.

    Returns:
        dict[str, Any]: The result.json contents, or a fallback dict when no task_dir is found.
    """
    out = subprocess.run(
        [
            str(python),
            str(Path(__file__).with_name("run.py")),
            "--repo",
            repo,
            "--base",
            base,
            "--spec",
            spec,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        return {"exit_status": "no result", "task_dir": None}
    m = re.search(r'"task_dir": "([^"]+)"', out.stdout)
    if m is None:
        return {"exit_status": "no result", "task_dir": None}
    task_dir = Path(m.group(1))
    result_path = task_dir / "result.json"
    try:
        with open(result_path) as f:
            result = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"exit_status": "no result", "task_dir": None}
    if not isinstance(result, dict):
        return {"exit_status": "no result", "task_dir": None}
    result["task_dir"] = str(task_dir)
    return result


def _rss(pid: int) -> int:
    """Return the worker's resident memory in bytes for *pid*.

    Args:
        pid: The worker process id.

    Returns:
        int: RSS in bytes.
    """
    result = subprocess.run(
        ["ps", "-o", "rss=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    )
    return int(result.stdout.strip() or 0) * 1024


def _calls(task_dir: Path) -> list[dict[str, Any]]:
    """Parse every shim line from *task_dir*/model-server.log.

    Args:
        task_dir: The task directory.

    Returns:
        list[dict[str, Any]]: Parsed shim call dicts.
    """
    log_path = task_dir / "model-server.log"
    if not log_path.exists():
        return []
    calls: list[dict[str, Any]] = []
    with open(log_path) as f:
        for line in f:
            parsed = parse_shim_line(line)
            if parsed is not None:
                calls.append(parsed)
    return calls


def parse_shim_line(line: str) -> dict[str, Any] | None:
    """One shim call line as numbers, or None when the line is something else.

    Uses `SHIM_LINE` with ``search``. Keys: ``run``, ``stop`` (strings) and ``prompt``,
    ``cached``, ``prefill``, ``prefill_ms``, ``think``, ``answer``, ``decode_ms``, ``streams``
    (ints).

    Args:
        line: A line of a run's ``model-server.log``.

    Returns:
        dict[str, Any] | None: The fields, or None.
    """
    m = SHIM_LINE.search(line)
    if m is None:
        return None
    return {
        "run": m.group("run"),
        "prompt": int(m.group("prompt")),
        "cached": int(m.group("cached")),
        "prefill": int(m.group("prefill")),
        "prefill_ms": int(m.group("prefill_ms")),
        "think": int(m.group("think")),
        "answer": int(m.group("answer")),
        "decode_ms": int(m.group("decode_ms")),
        "streams": int(m.group("streams")),
        "stop": m.group("stop"),
    }


def summarize(
    results: Iterable[Mapping[str, Any]], calls: Iterable[Mapping[str, Any]], wall_s: float,
    peak_rss_bytes: int,
) -> dict[str, Any]:  # fmt: skip
    """One stream count's figures from its runs' ``result.json`` files and shim calls.

    A run passed when ``exit_status == "Submitted"`` and ``outside_allowed_paths`` is empty.
    Generated tokens are ``think + answer`` summed over all calls.

    Args:
        results: Each run's ``result.json`` as a dict.
        calls: Every parsed shim line of those runs.
        wall_s: Seconds from the first run's start to the last run's end (over 0).
        peak_rss_bytes: The worker's peak resident memory while they ran.

    Returns:
        dict[str, Any]: ``runs``, ``passed`` (ints), ``generated`` (int), ``wall_s``,
        ``aggregate_tps`` (generated / wall_s, rounded to 0.1), ``prefill_tokens`` (int, sum of
        ``prefill``), ``peak_rss_gb`` (bytes / 1e9, rounded to 0.1).

    Raises:
        ValueError: ``wall_s`` is not over 0.
    """
    if wall_s <= 0:
        raise ValueError("wall_s must be over 0")
    results = list(results)
    calls = list(calls)
    runs = len(results)
    passed = sum(
        1
        for r in results
        if r.get("exit_status") == "Submitted" and r.get("outside_allowed_paths", []) == []
    )
    generated = sum(c["think"] + c["answer"] for c in calls)
    aggregate_tps = round(generated / wall_s, 1)
    prefill_tokens = sum(c["prefill"] for c in calls)
    peak_rss_gb = round(peak_rss_bytes / 1e9, 1)
    return {
        "runs": runs,
        "passed": passed,
        "generated": generated,
        "aggregate_tps": aggregate_tps,
        "prefill_tokens": prefill_tokens,
        "peak_rss_gb": peak_rss_gb,
        "wall_s": wall_s,
    }


def choose_streams(by_count: Mapping[int, Mapping[str, Any]]) -> int:
    """The stream count to use, from `summarize` output keyed by stream count.

    Start at the smallest count measured. Move up one measured count at a time while the next
    count's ``aggregate_tps`` is at least `GAIN` times the current one's and its ``passed`` is
    no lower than the smallest count's ``passed`` minus one; stop at the first that fails.

    Args:
        by_count: Figures per stream count, at least one.

    Returns:
        int: The chosen count.

    Raises:
        ValueError: ``by_count`` is empty.
    """
    if not by_count:
        raise ValueError("by_count is empty")

    sorted_counts = sorted(by_count)
    base = by_count[sorted_counts[0]]["passed"]
    current = sorted_counts[0]

    for n in sorted_counts[1:]:
        if (
            by_count[n]["aggregate_tps"] >= GAIN * by_count[current]["aggregate_tps"]
            and by_count[n]["passed"] >= base - 1
        ):
            current = n
        else:
            break

    return current


def run_set(
    specs: Sequence[str], streams: int, launch: Callable[[str], dict[str, Any]],
    rss: Callable[[], int], every_s: float = 5.0,
) -> tuple[list[dict[str, Any]], float, int]:  # fmt: skip
    """Run every spec, at most ``streams`` at once, sampling the worker's memory meanwhile.

    Uses a ``ThreadPoolExecutor(max_workers=streams)``; ``launch(spec)`` runs one task to its end
    and returns its ``result.json`` dict. A separate thread calls ``rss()`` every ``every_s``
    seconds (and once before the first launch) until all runs end, keeping the largest value.
    Wall time is ``time.monotonic()`` from before the first launch to after the last ends.

    Args:
        specs: Task spec paths, run in this order as slots free up.
        streams: Runs at once (at least 1).
        launch: Runs one spec and returns its result.
        rss: The worker's resident memory in bytes now.
        every_s: Seconds between memory samples.

    Returns:
        tuple[list[dict[str, Any]], float, int]: Results in ``specs`` order, wall seconds, and
        peak memory in bytes.

    Raises:
        ValueError: ``streams`` is under 1 or ``every_s`` is not positive finite.
    """
    if streams < 1:
        raise ValueError("streams must be at least 1")

    if not (every_s > 0 and math.isfinite(every_s)):
        raise ValueError("every_s must be a positive finite number")

    start = time.monotonic()
    peak = rss()
    done = threading.Event()
    lock = threading.Lock()

    def _sample():
        nonlocal peak
        while not done.wait(every_s):
            with lock:
                peak = max(peak, rss())

    thread = threading.Thread(target=_sample, daemon=True)
    thread.start()

    try:
        with ThreadPoolExecutor(max_workers=streams) as pool:
            results = pool.map(launch, specs)
    finally:
        done.set()
        thread.join()

    last_rss = rss()
    with lock:
        peak = max(peak, last_rss)

    return (list(results), time.monotonic() - start, peak)


def main(argv: list[str] | None = None) -> None:
    """``run`` one stream count, or ``choose`` the count from the measurements.

    ``run`` appends `summarize` output plus ``streams`` to ``--out`` as one JSON line;
    ``choose`` reads that file and prints `choose_streams` of it.

    ``run`` launches ``run.py --repo R --base B --spec S`` per spec with the local-coder venv's
    Python, reads ``task_dir`` from its stdout, then that run's ``result.json`` and the shim lines
    of its ``model-server.log``; memory is ``ps -o rss= -p <worker-pid>`` times 1024.

    Args:
        argv: Command-line arguments; ``sys.argv[1:]`` when None.
    """
    if argv is None:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd")

    run_p = sub.add_parser("run")
    run_p.add_argument("--streams", type=int, required=True)
    run_p.add_argument("--repo", required=True)
    run_p.add_argument("--base", default="origin/main")
    run_p.add_argument("--worker-pid", type=int, required=True)
    run_p.add_argument("--out", type=Path, required=True)
    run_p.add_argument(
        "--python",
        default=Path.home() / "home-ai/local-coder/.venv/bin/python",
    )
    run_p.add_argument("specs", nargs="+")

    choose_p = sub.add_parser("choose")
    choose_p.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)

    if args.cmd == "run":
        python = Path(args.python)
        repo = args.repo
        base = args.base
        worker_pid = args.worker_pid
        out_path = args.out
        specs = args.specs

        def _run_launch(spec: str) -> dict[str, Any]:
            return _launch(python, repo, base, spec)

        def _run_rss() -> int:
            return _rss(worker_pid)

        results, wall_s, peak = run_set(
            specs,
            streams=args.streams,
            launch=_run_launch,
            rss=_run_rss,
        )

        all_calls: list[dict[str, Any]] = []
        for r in results:
            task_dir = r.get("task_dir")
            if task_dir is not None:
                all_calls.extend(_calls(Path(task_dir)))

        summary = summarize(results, all_calls, wall_s, peak)
        line = json.dumps({"streams": args.streams, **summary})

        with open(out_path, "a") as f:
            f.write(line + "\n")
        print(line)  # noqa: T201

    elif args.cmd == "choose":
        by_count: dict[int, dict[str, Any]] = {}
        with open(args.out) as f:
            for line in f:
                entry = json.loads(line)
                by_count[entry["streams"]] = entry
        print(choose_streams(by_count))  # noqa: T201


if __name__ == "__main__":
    main()
