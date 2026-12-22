"""Tests for elapsed time measurement in bench_parallel.run_set (R-64)."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
bench_parallel = importlib.import_module("bench_parallel")


def test_run_set_elapsed_is_monotonic_diff(monkeypatch: pytest.MonkeyPatch) -> None:
    """run_set returns elapsed as end minus start using patched time.monotonic."""
    fake_time = SimpleNamespace(monotonic=Mock(side_effect=[41.0, 44.25]))
    monkeypatch.setattr(bench_parallel, "time", fake_time)

    specs = [str(Path("/tmp/fake_spec.md"))]
    launch = Mock(return_value={"task": "ok"})
    rss = Mock(return_value=7)

    results, elapsed, peak = bench_parallel.run_set(specs, streams=1, launch=launch, rss=rss)

    assert elapsed == 3.25
    assert results == [{"task": "ok"}]
    assert peak == 7
