"""Tests for choose_streams in bench_parallel."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)

GAIN = 1.15


def fig(tps: float, passed: int) -> dict:
    """Build a summary dict for a stream count."""
    return {"aggregate_tps": tps, "passed": passed}


def test_single_key_returns_it() -> None:
    """{2: fig(50, 6)} gives 2."""
    assert bench.choose_streams({2: fig(50, 6)}) == 2


def test_two_steps_up() -> None:
    """{2: fig(50, 6), 3: fig(58, 6), 4: fig(70, 6)} gives 4."""
    d = {2: fig(50, 6), 3: fig(58, 6), 4: fig(70, 6)}
    assert bench.choose_streams(d) == 4


def test_stops_at_first_failure() -> None:
    """{2: fig(50, 6), 3: fig(57, 6), 4: fig(90, 6)} gives 2."""
    d = {2: fig(50, 6), 3: fig(57, 6), 4: fig(90, 6)}
    assert bench.choose_streams(d) == 2


def test_exactly_at_gain() -> None:
    """{2: fig(100, 6), 3: fig(115, 6)} gives 3."""
    d = {2: fig(100, 6), 3: fig(115, 6)}
    assert bench.choose_streams(d) == 3


def test_pass_rate_drop() -> None:
    """Pass rate drop: lower passed blocks the move."""
    d = {2: fig(50, 6), 3: fig(80, 4)}
    assert bench.choose_streams(d) == 2
    d2 = {2: fig(50, 6), 3: fig(80, 5)}
    assert bench.choose_streams(d2) == 3


def test_unordered_keys_same_result() -> None:
    """Unordered keys {4: fig(70, 6), 2: fig(50, 6), 3: fig(58, 6)} give the same as test 2."""
    d = {4: fig(70, 6), 2: fig(50, 6), 3: fig(58, 6)}
    assert bench.choose_streams(d) == 4


def test_empty_raises_value_error() -> None:
    """{} raises ValueError."""
    with pytest.raises(ValueError):
        bench.choose_streams({})


@st.composite
def dict_with_set_keys(draw: "Any") -> dict:
    """Generate a dict with keys from a set of integers 1-8."""
    keys = draw(st.sets(st.integers(1, 8), min_size=1))
    return {k: draw(st.builds(fig, st.floats(1, 500), st.integers(0, 10))) for k in keys}


@settings(max_examples=200)
@given(d=dict_with_set_keys())
def test_hypothesis_result_is_key(d: dict) -> None:
    """Hypothesis: result is a key of the dict, and smallest key when all below GAIN."""
    result = bench.choose_streams(d)
    assert result in d
    smallest = min(d)
    if all(d[k]["aggregate_tps"] < GAIN * d[smallest]["aggregate_tps"] for k in d if k != smallest):
        assert result == smallest


def test_gain_exactly_met_moves_up() -> None:
    """A count exactly GAIN times faster moves up (20 * 1.15 is exactly 23.0 in floats)."""
    assert bench.choose_streams({2: fig(20, 6), 3: fig(23, 6)}) == 3
