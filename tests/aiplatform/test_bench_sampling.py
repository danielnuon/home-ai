"""Tests for run_set sampling edge cases in bench_parallel.py (R-64, bp5)."""

import importlib.util
import threading
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)


def test_run_set_every_s_zero_raises_value_error() -> None:
    """every_s=0 raises ValueError."""
    with pytest.raises(ValueError, match="every_s must be a positive finite number"):
        bench.run_set(["a"], streams=1, launch=lambda s: {}, rss=lambda: 0, every_s=0.0)


def test_run_set_every_s_negative_raises_value_error() -> None:
    """every_s=-1 raises ValueError."""
    with pytest.raises(ValueError, match="every_s must be a positive finite number"):
        bench.run_set(["a"], streams=1, launch=lambda s: {}, rss=lambda: 0, every_s=-1.0)


def test_run_set_every_s_inf_raises_value_error() -> None:
    """every_s=inf raises ValueError."""
    with pytest.raises(ValueError, match="every_s must be a positive finite number"):
        bench.run_set(["a"], streams=1, launch=lambda s: {}, rss=lambda: 0, every_s=float("inf"))


def test_run_set_every_s_nan_raises_value_error() -> None:
    """every_s=nan raises ValueError."""
    with pytest.raises(ValueError, match="every_s must be a positive finite number"):
        bench.run_set(["a"], streams=1, launch=lambda s: {}, rss=lambda: 0, every_s=float("nan"))


def test_run_set_launch_failure_cleans_up_sampler() -> None:
    """When launch raises, done is set and thread is joined."""
    done_event = threading.Event()
    sampled = threading.Event()
    sampler_thread_ref: list[threading.Thread | None] = [None]

    def rss() -> int:
        current = threading.current_thread()
        if current is not threading.main_thread():
            sampler_thread_ref[0] = current
            sampled.set()
        return 100

    def launch(s: str) -> dict:
        sampled.wait(timeout=5.0)
        done_event.set()
        raise RuntimeError("launch failed")

    with pytest.raises(RuntimeError, match="launch failed"):
        bench.run_set(["a"], streams=1, launch=launch, rss=rss, every_s=0.01)

    assert done_event.is_set()
    assert sampler_thread_ref[0] is not None
    assert not sampler_thread_ref[0].is_alive()


def test_run_set_active_sampling_intermediate_high_rss() -> None:
    """Sampler records intermediate high RSS while final sample is smaller."""
    call_count = 0
    sampled = threading.Event()

    def rss() -> int:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return 100
        if threading.current_thread() is not threading.main_thread():
            sampled.set()
            return 500
        return 50

    def launch(s: str) -> dict:
        sampled.wait(timeout=5.0)
        return {"spec": s}

    specs = ["a", "b"]
    _, _, peak = bench.run_set(specs, streams=2, launch=launch, rss=rss, every_s=0.01)
    assert peak == 500


def test_run_set_normal_order_preserved() -> None:
    """Results are returned in spec order with first sample before launch and final sample."""
    call_order = []

    def launch(s: str) -> dict:
        call_order.append(f"launch_{s}")
        return {"spec": s}

    def rss() -> int:
        call_order.append("rss")
        return 100

    specs = ["a", "b", "c"]
    results, _, _ = bench.run_set(specs, streams=2, launch=launch, rss=rss, every_s=0.01)
    assert results == [{"spec": "a"}, {"spec": "b"}, {"spec": "c"}]
    # First sample (before launch) should be first
    assert call_order[0] == "rss"
