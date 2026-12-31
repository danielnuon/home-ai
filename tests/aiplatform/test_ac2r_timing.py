"""Tests for _valid_counts, _valid_timing and aggregate_rate edge cases."""

import importlib
import sys
from collections.abc import Generator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_metrics = importlib.import_module("slot_metrics")


def _make_row(
    job: str = "code",
    lane: str = "local",
    result: str = "review",
    tokens_out: float = 10,
    decode_ms: float = 100,
    max_streams: int = 1,
) -> dict[str, object]:
    """Return a minimal row mapping for aggregate_rate."""
    return {
        "job": job,
        "lane": lane,
        "result": result,
        "tokens_out": tokens_out,
        "decode_ms": decode_ms,
        "max_streams": max_streams,
    }


# -- _valid_counts tests --


def test_valid_counts_normal() -> None:
    """Normal positive integers return the pair."""
    row = _make_row(tokens_out=100, decode_ms=500)
    assert slot_metrics._valid_counts(row) == (100, 500)


def test_valid_counts_zero_tokens() -> None:
    """Zero tokens_out is valid (non-negative)."""
    row = _make_row(tokens_out=0, decode_ms=100)
    assert slot_metrics._valid_counts(row) == (0, 100)


def test_valid_counts_max_i64() -> None:
    """Both at 2**63-1 is the upper bound and is valid."""
    max_i64 = 2**63 - 1
    row = _make_row(tokens_out=max_i64, decode_ms=max_i64)
    assert slot_metrics._valid_counts(row) == (max_i64, max_i64)


def test_valid_counts_tokens_over_upper_bound() -> None:
    """tokens_out past 2**63-1 returns None."""
    row = _make_row(tokens_out=2**63, decode_ms=100)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_decode_over_upper_bound() -> None:
    """decode_ms past 2**63-1 returns None."""
    row = _make_row(tokens_out=100, decode_ms=2**63)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_negative_tokens() -> None:
    """Negative tokens_out returns None."""
    row = _make_row(tokens_out=-1, decode_ms=100)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_zero_decode() -> None:
    """Zero decode_ms returns None (must be >= 1)."""
    row = _make_row(tokens_out=100, decode_ms=0)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_one_ms() -> None:
    """decode_ms=1 is the lower bound and is valid."""
    row = _make_row(tokens_out=100, decode_ms=1)
    assert slot_metrics._valid_counts(row) == (100, 1)


def test_valid_counts_bool_tokens() -> None:
    """Bool tokens_out is rejected."""
    row = _make_row(tokens_out=True, decode_ms=100)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_bool_decode() -> None:
    """Bool decode_ms is rejected."""
    row = _make_row(tokens_out=100, decode_ms=False)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_absent_tokens() -> None:
    """Missing tokens_out returns None."""
    row = {"job": "code", "lane": "local", "result": "review"}
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_absent_decode() -> None:
    """Missing decode_ms returns None."""
    row = _make_row(tokens_out=100)
    del row["decode_ms"]
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_float_tokens() -> None:
    """Float tokens_out is rejected."""
    row = _make_row(tokens_out=10.5, decode_ms=100)
    assert slot_metrics._valid_counts(row) is None


def test_valid_counts_float_decode() -> None:
    """Float decode_ms is rejected."""
    row = _make_row(tokens_out=100, decode_ms=100.0)
    assert slot_metrics._valid_counts(row) is None


# -- _valid_timing tests --


def test_valid_timing_normal() -> None:
    """Normal row returns correct throughput."""
    row = _make_row(tokens_out=100, decode_ms=500)
    assert slot_metrics._valid_timing(row) == 200.0


def test_valid_timing_zero_tokens() -> None:
    """Zero tokens_out gives zero throughput."""
    row = _make_row(tokens_out=0, decode_ms=100)
    assert slot_metrics._valid_timing(row) == 0.0


def test_valid_timing_negative_tokens() -> None:
    """Negative tokens_out returns None."""
    row = _make_row(tokens_out=-1, decode_ms=100)
    assert slot_metrics._valid_timing(row) is None


def test_valid_timing_zero_decode() -> None:
    """Zero decode_ms returns None."""
    row = _make_row(tokens_out=100, decode_ms=0)
    assert slot_metrics._valid_timing(row) is None


def test_valid_timing_bool_tokens() -> None:
    """Bool tokens_out returns None."""
    row = _make_row(tokens_out=True, decode_ms=100)
    assert slot_metrics._valid_timing(row) is None


def test_valid_timing_absent_fields() -> None:
    """Missing fields return None."""
    row: dict[str, object] = {}
    assert slot_metrics._valid_timing(row) is None


# -- aggregate_rate table tests at n=1 and n=8 --


def test_aggregate_n1_single_row() -> None:
    """Single row at n=1 gives 100 tps."""
    row = _make_row(tokens_out=10, decode_ms=100, max_streams=1)
    assert slot_metrics.aggregate_rate([row], 1) == 100.0


def test_aggregate_n8_single_row() -> None:
    """Single row at n=8 with max_streams=8 gives 800 tps."""
    row = _make_row(tokens_out=10, decode_ms=100, max_streams=8)
    assert slot_metrics.aggregate_rate([row], 8) == 800.0


def test_aggregate_n8_multiple_rows() -> None:
    """Two rows at n=8 both with max_streams=8."""
    rows = [
        _make_row(tokens_out=10, decode_ms=100, max_streams=8),
        _make_row(tokens_out=20, decode_ms=100, max_streams=8),
    ]
    # (10+20)*1000/(100+100) * 8 = 30000/200 * 8 = 150*8 = 1200
    assert slot_metrics.aggregate_rate(rows, 8) == 1200.0


def test_aggregate_n1_multiple_rows() -> None:
    """Two rows at n=1 both with max_streams=1."""
    rows = [
        _make_row(tokens_out=30, decode_ms=1000, max_streams=1),
        _make_row(tokens_out=90, decode_ms=2000, max_streams=1),
    ]
    # (30+90)*1000/(1000+2000) * 1 = 120000/3000 = 40.0
    assert slot_metrics.aggregate_rate(rows, 1) == 40.0


# -- generator with all counts at 2**63-1 --


def test_aggregate_generator_max_i64() -> None:
    """Generator with all counts at 2**63-1 works."""
    max_i64 = 2**63 - 1

    def gen() -> "Generator[dict[str, object], None, None]":
        yield _make_row(tokens_out=max_i64, decode_ms=max_i64, max_streams=1)
        yield _make_row(tokens_out=max_i64, decode_ms=max_i64, max_streams=1)

    result = slot_metrics.aggregate_rate(gen(), 1)
    # (2*max_i64)*1000/(2*max_i64) * 1 = 1000.0
    assert result == 1000.0


# -- either count past the upper bound --


def test_aggregate_tokens_over_bound() -> None:
    """tokens_out past 2**63-1 makes aggregate return None."""
    row = _make_row(tokens_out=2**63, decode_ms=100, max_streams=1)
    assert slot_metrics.aggregate_rate([row], 1) is None


def test_aggregate_decode_over_bound() -> None:
    """decode_ms past 2**63-1 makes aggregate return None."""
    row = _make_row(tokens_out=100, decode_ms=2**63, max_streams=1)
    assert slot_metrics.aggregate_rate([row], 1) is None


# -- negative and 1ms --


def test_aggregate_negative_tokens() -> None:
    """Negative tokens_out makes aggregate return None."""
    row = _make_row(tokens_out=-1, decode_ms=100, max_streams=1)
    assert slot_metrics.aggregate_rate([row], 1) is None


def test_aggregate_1ms_decode() -> None:
    """decode_ms=1 is valid and computes correctly."""
    row = _make_row(tokens_out=500, decode_ms=1, max_streams=1)
    # 500*1000/1 * 1 = 500000.0
    assert slot_metrics.aggregate_rate([row], 1) == 500000.0


# -- bool max_streams --


def test_aggregate_bool_max_streams() -> None:
    """Bool max_streams makes aggregate return None."""
    row = _make_row(tokens_out=10, decode_ms=100, max_streams=True)
    assert slot_metrics.aggregate_rate([row], 1) is None


# -- absent max_streams --


def test_aggregate_absent_max_streams() -> None:
    """Absent max_streams makes aggregate return None."""
    row = _make_row(tokens_out=10, decode_ms=100)
    del row["max_streams"]
    assert slot_metrics.aggregate_rate([row], 1) is None


# -- one invalid row among valid rows --


def test_aggregate_one_invalid_among_valid() -> None:
    """One invalid row among valid rows returns None."""
    rows = [
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out=-1, decode_ms=100, max_streams=1),
        _make_row(tokens_out=20, decode_ms=100, max_streams=1),
    ]
    assert slot_metrics.aggregate_rate(rows, 1) is None


# -- only lower counts --


def test_aggregate_only_lower_max_streams() -> None:
    """All max_streams below n returns None (never reached n)."""
    rows = [
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out=20, decode_ms=100, max_streams=2),
    ]
    assert slot_metrics.aggregate_rate(rows, 3) is None


# -- foreign lane --


def test_aggregate_foreign_lane() -> None:
    """Foreign lane is ignored."""
    rows = [
        _make_row(lane="infra", tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
    ]
    assert slot_metrics.aggregate_rate(rows, 1) == 100.0


# -- infra result --


def test_aggregate_infra_job() -> None:
    """Infra jobs are ignored."""
    rows = [
        _make_row(job="infra", tokens_out=10, decode_ms=100, max_streams=1),
        _make_row(tokens_out=10, decode_ms=100, max_streams=1),
    ]
    assert slot_metrics.aggregate_rate(rows, 1) == 100.0


# -- unequal durations and mixed failed/accepted, no rounding --


def test_aggregate_unequal_durations_mixed() -> None:
    """Unequal durations and mixed results without rounding."""
    rows = [
        _make_row(tokens_out=30, decode_ms=1000, max_streams=4),
        _make_row(tokens_out=90, decode_ms=2000, max_streams=2, result="failed"),
    ]
    # SUM(tokens)=120, SUM(ms)=3000, n=4
    # 4*1000*120/3000 = 480000/3000 = 160.0
    assert slot_metrics.aggregate_rate(rows, 4) == 160.0


def test_aggregate_unequal_durations_mixed_n2() -> None:
    """Unequal durations, n=2, one reached n."""
    rows = [
        _make_row(tokens_out=30, decode_ms=1000, max_streams=1),
        _make_row(tokens_out=90, decode_ms=2000, max_streams=2, result="failed"),
    ]
    # SUM(tokens)=120, SUM(ms)=3000, n=2
    # 2*1000*120/3000 = 240000/3000 = 80.0
    assert slot_metrics.aggregate_rate(rows, 2) == 80.0


# -- formula verification with different token totals --


def test_aggregate_formula_verification() -> None:
    """Verify formula with three rows of different token totals."""
    rows = [
        _make_row(tokens_out=100, decode_ms=1000, max_streams=1),
        _make_row(tokens_out=200, decode_ms=2000, max_streams=1),
        _make_row(tokens_out=300, decode_ms=3000, max_streams=1),
    ]
    # SUM(tokens)=600, SUM(ms)=6000, n=1
    # 1*1000*600/6000 = 100.0
    assert slot_metrics.aggregate_rate(rows, 1) == 100.0
