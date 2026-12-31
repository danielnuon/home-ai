"""Offline tests for slot_metrics.stream_rates decode throughput."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_metrics = importlib.import_module("slot_metrics")


def test_one_shot_input() -> None:
    """Thirty tokens in two thousand ms gives fifteen tps."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 30, "decode_ms": 2000}
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 1
    assert median_tps == 15.0


def test_ignored_review_job() -> None:
    """Rows with job other than 'code' are ignored."""
    rows = [
        {"job": "review", "lane": "local", "result": "review", "tokens_out": 30, "decode_ms": 2000}
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 0
    assert measured == 0
    assert median_tps is None


def test_infra_rows_ignored() -> None:
    """Infrastructure runs are ignored."""
    rows = [
        {"job": "code", "lane": "infra", "result": "review", "tokens_out": 30, "decode_ms": 2000}
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 0
    assert measured == 0
    assert median_tps is None


def test_no_timings() -> None:
    """Completed attempt without timing fields returns None median."""
    rows = [{"job": "code", "lane": "local", "result": "failed"}]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 0
    assert median_tps is None


def test_zeros() -> None:
    """Zero tokens_out or zero decode_ms are skipped."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 0, "decode_ms": 100},
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 10, "decode_ms": 0},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 2
    assert measured == 1
    assert median_tps == 0.0


def test_negative_counts() -> None:
    """Negative tokens_out or decode_ms are skipped."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": -1, "decode_ms": 100},
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 10, "decode_ms": -1},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 2
    assert measured == 0
    assert median_tps is None


def test_counts_missing_on_one_trial() -> None:
    """Missing tokens_out on just one trial skips timing but counts completed."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 30, "decode_ms": 2000},
        {"job": "code", "lane": "local", "result": "review", "decode_ms": 1000},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 2
    assert measured == 1
    assert median_tps == 15.0


def test_bool_skipped() -> None:
    """Bool values for tokens_out or decode_ms are skipped."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": True, "decode_ms": 100},
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 10, "decode_ms": False},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 2
    assert measured == 0
    assert median_tps is None


def test_enormous_integers() -> None:
    """Integers exceeding signed 64-bit are refused as missing counts."""
    huge = 2**63
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": huge, "decode_ms": 100},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 0
    assert median_tps is None


def test_three_rates_different_token_totals() -> None:
    """Three attempts with different token totals produce correct median."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 100, "decode_ms": 1000},
        {"job": "code", "lane": "local", "result": "failed", "tokens_out": 200, "decode_ms": 1000},
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 50, "decode_ms": 1000},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 3
    assert measured == 3
    assert median_tps == 100.0


def test_even_median() -> None:
    """Even number of samples uses statistics.median correctly."""
    rows = [
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 100, "decode_ms": 1000},
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 200, "decode_ms": 1000},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 2
    assert measured == 2
    assert median_tps == 150.0


def test_non_mapping_rows_ignored() -> None:
    """Non-mapping rows are skipped."""
    rows = [
        "string",
        42,
        None,
        {"job": "code", "lane": "local", "result": "review", "tokens_out": 30, "decode_ms": 2000},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 1
    assert median_tps == 15.0


def test_failures_timeouts_recorded_as_failed() -> None:
    """Failed and timeout results are counted as completed."""
    rows = [
        {"job": "code", "lane": "local", "result": "failed", "tokens_out": 50, "decode_ms": 500},
    ]
    completed, measured, median_tps = slot_metrics.stream_rates(rows)
    assert completed == 1
    assert measured == 1
    assert median_tps == 100.0
