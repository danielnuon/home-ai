"""Tests for run_set in bench_parallel.py (R-64, bp3a)."""

import importlib.util
import threading
import time
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)


def _make_launch_with_concurrency_tracker() -> tuple:
    """Return (launch, tracker) where launch tracks concurrent calls."""
    lock = threading.Lock()
    current = 0
    peak_concurrent = 0

    def launch(spec: str) -> dict:
        nonlocal current, peak_concurrent
        with lock:
            current += 1
            peak_concurrent = max(peak_concurrent, current)
        time.sleep(0.05)
        with lock:
            current -= 1
        return {"spec": spec}

    return launch, lambda: peak_concurrent


def test_run_set_returns_results_in_order_and_time_over_zero() -> None:
    """run_set returns results in spec order and a wall time over 0."""
    specs = ["a", "b", "c"]

    def launch(s):
        return {"spec": s}

    def rss():
        return 100

    results, wall, _peak = bench.run_set(specs, streams=2, launch=launch, rss=rss)
    assert results == [{"spec": "a"}, {"spec": "b"}, {"spec": "c"}]
    assert wall > 0


def test_run_set_streams_two_most_at_once_is_two() -> None:
    """With streams=2 and 4 specs sleeping 0.05 s, the most at once is exactly 2."""
    launch, get_peak = _make_launch_with_concurrency_tracker()
    specs = ["a", "b", "c", "d"]
    bench.run_set(specs, streams=2, launch=launch, rss=lambda: 100)
    assert get_peak() == 2


def test_run_set_streams_one_most_at_once_is_one() -> None:
    """With streams=1 the most at once is 1."""
    launch, get_peak = _make_launch_with_concurrency_tracker()
    specs = ["a", "b", "c", "d"]
    bench.run_set(specs, streams=1, launch=launch, rss=lambda: 100)
    assert get_peak() == 1


def test_run_set_peak_memory_is_largest_rss_value() -> None:
    """Peak memory is the largest rss() value: fake returns 1,5,3,3,3... gives 5."""
    rss_values = iter([1, 5, 3, 3, 3])

    def rss() -> int:
        try:
            return next(rss_values)
        except StopIteration:
            return 3

    def launch(s):
        return {"spec": s}

    specs = ["a", "b"]
    _, _, peak = bench.run_set(specs, streams=2, launch=launch, rss=rss, every_s=0.01)
    assert peak == 5


def test_run_set_streams_zero_raises_value_error() -> None:
    """streams=0 raises ValueError."""
    with pytest.raises(ValueError):
        bench.run_set(["a"], streams=0, launch=lambda s: {}, rss=lambda: 0)
