"""Offline tests for compare_windows in scripts/local-coder/tuning.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
tuning = __import__("importlib").import_module("tuning")


def _make(persona: str = "alice", result: str = "review", **extra: object) -> dict[str, object]:
    """Build a minimal attempt mapping."""
    return {"persona": persona, "result": result, **extra}


# C1: Empty generators
def test_empty_generators() -> None:
    """Empty inputs yield an empty result list."""
    result = tuning.compare_windows([], [])
    assert result == []


# C1: One persona in both
def test_single_persona_both() -> None:
    """A persona present in both windows produces one row."""
    before = [_make("alice", "review", tokens_in=10, tokens_out=20)]
    after = [_make("alice", "review", tokens_in=30, tokens_out=40)]
    rows = tuning.compare_windows(before, after)
    assert len(rows) == 1
    row = rows[0]
    assert row["persona"] == "alice"
    assert row["before_attempts"] == 1
    assert row["after_attempts"] == 1
    assert row["before_pass_pct"] == 100.0
    assert row["after_pass_pct"] == 100.0
    assert row["before_tokens"] == 30
    assert row["after_tokens"] == 70


# Disappearing persona
def test_disappearing_persona() -> None:
    """A persona in before but not after shows zero after values."""
    before = [_make("bob", "review")]
    after: list[dict[str, object]] = []
    rows = tuning.compare_windows(before, after)
    assert len(rows) == 1
    assert rows[0]["persona"] == "bob"
    assert rows[0]["before_attempts"] == 1
    assert rows[0]["after_attempts"] == 0
    assert rows[0]["before_pass_pct"] == 100.0
    assert rows[0]["after_pass_pct"] is None


# New persona
def test_new_persona() -> None:
    """A persona only in after shows zero before values."""
    before: list[dict[str, object]] = []
    after = [_make("carol", "failed")]
    rows = tuning.compare_windows(before, after)
    assert len(rows) == 1
    assert rows[0]["persona"] == "carol"
    assert rows[0]["before_attempts"] == 0
    assert rows[0]["after_attempts"] == 1
    assert rows[0]["before_pass_pct"] is None
    assert rows[0]["after_pass_pct"] == 0.0


# Failed and infra with successes
def test_mixed_results() -> None:
    """Pass pct uses review/(review+failed), infra excluded."""
    before = [
        _make("dave", "review"),
        _make("dave", "failed"),
        _make("dave", "infra"),
    ]
    after = [
        _make("dave", "review"),
        _make("dave", "review"),
        _make("dave", "failed"),
    ]
    rows = tuning.compare_windows(before, after)
    assert len(rows) == 1
    # before: 1 review, 1 failed, 1 infra => pass = 1/2*100 = 50.0
    assert rows[0]["before_pass_pct"] == 50.0
    # after: 2 review, 1 failed => pass = 2/3*100 = 66.67
    assert rows[0]["after_pass_pct"] == 66.67


# Exact rounding
def test_exact_rounding() -> None:
    """Pass percentage rounds to two decimals correctly."""
    before = [_make("eve", "review")]
    after = [
        _make("eve", "review"),
        _make("eve", "review"),
        _make("eve", "review"),
        _make("eve", "failed"),
        _make("eve", "failed"),
    ]
    rows = tuning.compare_windows(before, after)
    assert rows[0]["before_pass_pct"] == 100.0
    assert rows[0]["after_pass_pct"] == 60.0


# Missing measurement causing no token total
def test_missing_measurement_no_tokens() -> None:
    """If not every attempt is measured, token total is None."""
    before = [
        _make("frank", "review", tokens_in=10, tokens_out=20),
        _make("frank", "failed"),  # no tokens
    ]
    after: list[dict[str, object]] = []
    rows = tuning.compare_windows(before, after)
    assert rows[0]["before_tokens"] is None
    assert rows[0]["after_tokens"] is None


# Zero counted tokens
def test_zero_tokens() -> None:
    """Zero token values are valid measurements."""
    before = [_make("grace", "review", tokens_in=0, tokens_out=0)]
    after: list[dict[str, object]] = []
    rows = tuning.compare_windows(before, after)
    assert rows[0]["before_tokens"] == 0
    assert rows[0]["after_tokens"] is None


# Multiple personas sorted union
def test_sorted_union_personas() -> None:
    """Result rows are sorted by persona name."""
    before = [_make("zebra", "review"), _make("alpha", "review")]
    after = [_make("middle", "review")]
    rows = tuning.compare_windows(before, after)
    assert len(rows) == 3
    assert rows[0]["persona"] == "alpha"
    assert rows[1]["persona"] == "middle"
    assert rows[2]["persona"] == "zebra"


# Only infra results
def test_only_infra_results() -> None:
    """When only infra results exist, pass pct is None."""
    before = [_make("ivan", "infra")]
    after = [_make("ivan", "infra")]
    rows = tuning.compare_windows(before, after)
    assert rows[0]["before_pass_pct"] is None
    assert rows[0]["after_pass_pct"] is None
