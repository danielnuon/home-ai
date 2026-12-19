"""Tests for parse_shim_line and summarize in bench_parallel."""

import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "bench_parallel.py"
_SPEC = importlib.util.spec_from_file_location("bench_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)

LINE = (
    "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, think 300"
    " answer 120 in 5100 ms, streams 2, stop finished"
)


def test_parse_shim_line_returns_expected_dict() -> None:
    """parse_shim_line(LINE) equals the expected dict with every number as int."""
    result = bench.parse_shim_line(LINE)
    assert result == {
        "run": "ab12",
        "prompt": 9000,
        "cached": 8000,
        "prefill": 1000,
        "prefill_ms": 450,
        "think": 300,
        "answer": 120,
        "decode_ms": 5100,
        "streams": 2,
        "stop": "finished",
    }
    for k, v in result.items():
        if k in ("run", "stop"):
            assert isinstance(v, str)
        else:
            assert isinstance(v, int)


def test_parse_shim_line_with_timestamp_prefix() -> None:
    """A line with a timestamp prefix parses the same."""
    line_with_ts = "12:00:01 " + LINE
    result = bench.parse_shim_line(line_with_ts)
    assert result == {
        "run": "ab12",
        "prompt": 9000,
        "cached": 8000,
        "prefill": 1000,
        "prefill_ms": 450,
        "think": 300,
        "answer": 120,
        "decode_ms": 5100,
        "streams": 2,
        "stop": "finished",
    }


def test_parse_shim_line_returns_none_for_bad_lines() -> None:
    """Unparsed, empty, and streams x lines give None."""
    assert bench.parse_shim_line("shim: unparsed reply") is None
    assert bench.parse_shim_line("") is None
    bad_line = (
        "shim: call ab12 prompt 9000 cached 8000 prefill 1000 in 450 ms, "
        "think 300 answer 120 in 5100 ms, streams x, stop finished"
    )
    assert bench.parse_shim_line(bad_line) is None


def test_summarize_basic() -> None:
    """Summarize with two results and two calls gives the expected figures."""
    results = [
        {"exit_status": "Submitted", "outside_allowed_paths": []},
        {"exit_status": "LimitsExceeded", "outside_allowed_paths": []},
    ]
    calls = [
        {"think": 300, "answer": 120, "prefill": 1000},
        {"think": 0, "answer": 80, "prefill": 50},
    ]
    summary = bench.summarize(results, calls, wall_s=100, peak_rss_bytes=21_400_000_000)
    assert summary["runs"] == 2
    assert summary["passed"] == 1
    assert summary["generated"] == 500
    assert summary["aggregate_tps"] == 5.0
    assert summary["prefill_tokens"] == 1050
    assert summary["peak_rss_gb"] == 21.4
    assert summary["wall_s"] == 100


def test_summarize_outside_path_fails() -> None:
    """A Submitted run that touched an outside path does not pass."""
    results = [
        {"exit_status": "Submitted", "outside_allowed_paths": ["README.md"]},
    ]
    calls = [
        {"think": 300, "answer": 120, "prefill": 1000},
    ]
    summary = bench.summarize(results, calls, wall_s=100, peak_rss_bytes=1_000_000_000)
    assert summary["passed"] == 0


def test_summarize_missing_outside_allowed_paths_passes() -> None:
    """A result missing outside_allowed_paths but Submitted passes."""
    results = [
        {"exit_status": "Submitted"},
    ]
    calls = [
        {"think": 300, "answer": 120, "prefill": 1000},
    ]
    summary = bench.summarize(results, calls, wall_s=100, peak_rss_bytes=1_000_000_000)
    assert summary["passed"] == 1


def test_summarize_wall_s_zero_raises() -> None:
    """wall_s=0 raises ValueError."""
    with pytest.raises(ValueError):
        bench.summarize([], [], wall_s=0, peak_rss_bytes=0)


def test_summarize_wall_s_negative_raises() -> None:
    """wall_s=-1 raises ValueError."""
    with pytest.raises(ValueError):
        bench.summarize([], [], wall_s=-1, peak_rss_bytes=0)


def test_summarize_generators_same_as_lists() -> None:
    """Generators for results and calls give the same figures as lists."""
    results_list = [
        {"exit_status": "Submitted", "outside_allowed_paths": []},
        {"exit_status": "LimitsExceeded", "outside_allowed_paths": []},
    ]
    calls_list = [
        {"think": 300, "answer": 120, "prefill": 1000},
        {"think": 0, "answer": 80, "prefill": 50},
    ]
    summary_list = bench.summarize(
        results_list, calls_list, wall_s=100, peak_rss_bytes=21_400_000_000
    )
    summary_gen = bench.summarize(
        iter(results_list), iter(calls_list), wall_s=100, peak_rss_bytes=21_400_000_000
    )
    assert summary_list == summary_gen


def test_summarize_no_calls() -> None:
    """No calls gives generated 0 and aggregate_tps 0.0."""
    results = [
        {"exit_status": "Submitted", "outside_allowed_paths": []},
    ]
    summary = bench.summarize(results, [], wall_s=100, peak_rss_bytes=1_000_000_000)
    assert summary["generated"] == 0
    assert summary["aggregate_tps"] == 0.0
