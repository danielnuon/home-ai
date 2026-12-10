"""Tests for model_time share computation (spec 8.11.7)."""

from datetime import UTC, datetime, timedelta

from aiplatform.operations.resources import model_time

T = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def call(role: str, prefill: int, decode: int, when: datetime = T) -> dict:
    """Build a call dict for model_time tests."""
    return {
        "time": when.isoformat(),
        "role": role,
        "prefill_ms": prefill,
        "decode_ms": decode,
    }


def test_empty_calls() -> None:
    """Test 1: empty calls yield 100% share, 0 seconds, not at risk."""
    result = model_time([], T)
    assert result.share_pct == 100
    assert result.engineering_s == 0
    assert result.other_s == 0
    assert result.at_risk is False


def test_eng_and_other() -> None:
    """Test 2: ENG-1 1000+2000 ms and KNW-2 3000+3000 ms."""
    calls = [
        call("ENG-1", 1000, 2000),
        call("KNW-2", 3000, 3000),
    ]
    result = model_time(calls, T)
    assert result.engineering_s == 3.0
    assert result.other_s == 6.0
    assert result.share_pct == 33
    assert result.at_risk is True


def test_owner_roles_excluded() -> None:
    """Test 3: lead:atlas and GATE-1 calls are left out on both sides."""
    calls = [
        call("lead:atlas", 1000, 1000),
        call("GATE-1", 2000, 2000),
        call("ENG-1", 500, 500),
    ]
    result = model_time(calls, T)
    assert result.engineering_s == 1.0
    assert result.other_s == 0.0
    assert result.share_pct == 100


def test_24h_window() -> None:
    """Test 4: call 24h 1s before T is left out; exactly 24h before is counted."""
    old_call = call("ENG-1", 1000, 1000, when=T - timedelta(hours=24, seconds=1))
    edge_call = call("ENG-1", 1000, 1000, when=T - timedelta(hours=24))
    recent_call = call("ENG-1", 1000, 1000, when=T)
    result = model_time([old_call, edge_call, recent_call], T)
    assert result.engineering_s == 4.0
    assert result.other_s == 0.0


def test_only_engineering_and_floor() -> None:
    """Test 5: only engineering share 100 not at risk; share 50 not at risk."""
    only_eng = [call("ENG-1", 1000, 1000)]
    result = model_time(only_eng, T)
    assert result.share_pct == 100
    assert result.at_risk is False

    exact_half = [
        call("ENG-1", 1000, 1000),
        call("KNW-2", 1000, 1000),
    ]
    result = model_time(exact_half, T)
    assert result.share_pct == 50
    assert result.at_risk is False
