"""Offline tests for persona_totals in scripts/local-coder/tuning.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
tuning = __import__("importlib").import_module("tuning")


def _make(persona: str = "alice", result: str = "review", **extra: object) -> dict[str, object]:
    """Build a minimal attempt mapping."""
    return {"persona": persona, "result": result, **extra}


# C1: Empty iterable
def test_empty_iterable() -> None:
    """Empty input yields empty output."""
    assert tuning.persona_totals([]) == {}


# C1: One attempt
def test_single_attempt() -> None:
    """A single review attempt counts once."""
    result = tuning.persona_totals([_make()])
    assert result == {
        "alice": {
            "attempts": 1,
            "review": 1,
            "failed": 0,
            "infra": 0,
            "measured": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
    }


# C1: Many attempts
def test_many_attempts() -> None:
    """Multiple attempts across personas aggregate correctly."""
    attempts = [
        _make("alice", "review"),
        _make("alice", "failed"),
        _make("bob", "infra"),
    ]
    result = tuning.persona_totals(attempts)
    assert len(result) == 2
    assert result["alice"]["attempts"] == 2
    assert result["alice"]["review"] == 1
    assert result["alice"]["failed"] == 1
    assert result["bob"]["attempts"] == 1
    assert result["bob"]["infra"] == 1


# C2: Stable sorted keys
def test_sorted_keys() -> None:
    """Result keys are sorted alphabetically."""
    attempts = [
        _make("zebra", "review"),
        _make("alpha", "review"),
    ]
    result = tuning.persona_totals(attempts)
    assert list(result.keys()) == ["alpha", "zebra"]


# C3: Duplicates (same id twice)
def test_duplicate_ids_both_count() -> None:
    """Two attempts for the same id both count."""
    attempts = [
        _make("alice", "review", id="x1"),
        _make("alice", "review", id="x1"),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["attempts"] == 2


# C4: Invalid result is skipped
def test_invalid_result_skipped() -> None:
    """Results other than review/failed/infra are excluded."""
    attempts = [
        _make("alice", "success"),
        _make("alice", "review"),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["attempts"] == 1


# C5: Unknown persona becomes "unspecified"
def test_unknown_persona() -> None:
    """Invalid persona names are grouped under 'unspecified'."""
    attempts = [
        _make("INVALID!", "review"),
        _make("valid-name", "review"),
    ]
    result = tuning.persona_totals(attempts)
    assert "unspecified" in result
    assert result["unspecified"]["attempts"] == 1
    assert "valid-name" in result


# C6: First line alone (persona missing)
def test_missing_persona() -> None:
    """Missing persona field falls back to 'unspecified'."""
    attempts = [{"result": "review"}]
    result = tuning.persona_totals(attempts)
    assert result["unspecified"]["attempts"] == 1


# Partial fields
def test_partial_fields() -> None:
    """Attempts with only result field work."""
    attempts = [{"result": "failed"}]
    result = tuning.persona_totals(attempts)
    assert result["unspecified"]["attempts"] == 1


# Negative/bool token counts
def test_negative_tokens_ignored() -> None:
    """Negative token counts do not become measurements."""
    attempts = [
        _make("alice", "review", tokens_in=-1, tokens_out=100),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["measured"] == 0


def test_bool_tokens_ignored() -> None:
    """Bool token counts are never measurements."""
    attempts = [
        _make("alice", "review", tokens_in=True, tokens_out=100),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["measured"] == 0


def test_null_tokens_ignored() -> None:
    """Null token counts are never measurements."""
    attempts = [
        _make("alice", "review", tokens_in=None, tokens_out=100),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["measured"] == 0


# Token measurement counting
def test_token_measurement_counts() -> None:
    """Both non-negative exact ints increment measured and token totals."""
    attempts = [
        _make("alice", "review", tokens_in=10, tokens_out=20),
        _make("alice", "failed", tokens_in=5, tokens_out=15),
    ]
    result = tuning.persona_totals(attempts)
    assert result["alice"]["measured"] == 2
    assert result["alice"]["tokens_in"] == 15
    assert result["alice"]["tokens_out"] == 35


# No extraneous values
def test_no_extraneous_values() -> None:
    """Output contains only the specified keys."""
    attempts = [_make("alice", "review", tokens_in=10, tokens_out=20, id="x1", notes="hi")]
    result = tuning.persona_totals(attempts)
    expected_keys = {"attempts", "review", "failed", "infra", "measured", "tokens_in", "tokens_out"}
    assert set(result["alice"].keys()) == expected_keys
