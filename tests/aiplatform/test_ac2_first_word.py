"""Offline tests for slot_evidence.chat_signal."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_evidence = __import__("importlib").import_module("slot_evidence")


def test_empty_input_returns_unknown() -> None:
    """Empty input has no rows so the result is unknown."""
    assert slot_evidence.chat_signal([]) == "unknown"


def test_zero_is_ok() -> None:
    """Numeric zero is accepted and results in ok."""
    rows = [{"first_word_ms": 0}]
    assert slot_evidence.chat_signal(rows) == "ok"


def test_exactly_3000_passes() -> None:
    """Exactly 3000 is not slow; it passes."""
    rows = [{"first_word_ms": 3000}]
    assert slot_evidence.chat_signal(rows) == "ok"


def test_just_over_3000_is_slow() -> None:
    """A value just over 3000 triggers slow."""
    rows = [{"first_word_ms": 3001}]
    assert slot_evidence.chat_signal(rows) == "slow"


def test_non_finite_floats_are_unknown() -> None:
    """NaN and infinity are treated as unknown."""
    rows = [{"first_word_ms": float("nan")}]
    assert slot_evidence.chat_signal(rows) == "unknown"
    rows = [{"first_word_ms": float("inf")}]
    assert slot_evidence.chat_signal(rows) == "unknown"
    rows = [{"first_word_ms": float("-inf")}]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_missing_first_word_ms_despite_fast_first_token() -> None:
    """Missing first_word_ms is unknown even when first_token_ms is present."""
    rows = [{"first_token_ms": 100}]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_bool_is_unknown() -> None:
    """Boolean values for first_word_ms are treated as unknown."""
    rows = [{"first_word_ms": True}]
    assert slot_evidence.chat_signal(rows) == "unknown"
    rows = [{"first_word_ms": False}]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_mixed_valid_and_invalid_samples() -> None:
    """Mixed valid and invalid samples: unknown dominates when no slow."""
    rows = [
        {"first_word_ms": 100},
        {"first_word_ms": -1},
        {"first_word_ms": 200},
    ]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_slow_sample_with_unknown_sample() -> None:
    """Slow dominates unknown in either order."""
    rows = [
        {"first_word_ms": 4000},
        {"first_word_ms": -1},
    ]
    assert slot_evidence.chat_signal(rows) == "slow"
    rows = [
        {"first_word_ms": -1},
        {"first_word_ms": 4000},
    ]
    assert slot_evidence.chat_signal(rows) == "slow"


def test_non_number_string_is_unknown() -> None:
    """A non-number string for first_word_ms is unknown."""
    rows = [{"first_word_ms": "not_a_number"}]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_invalid_mapping_is_unknown() -> None:
    """A non-mapping row is treated as missing evidence (unknown)."""
    rows = ["not a mapping"]
    assert slot_evidence.chat_signal(rows) == "unknown"
    rows = [42, {"first_word_ms": 100}]
    assert slot_evidence.chat_signal(rows) == "unknown"


def test_single_use_iterator() -> None:
    """The function should consume rows once via a single-use iterator."""

    def gen() -> dict:
        yield {"first_word_ms": 100}

    assert slot_evidence.chat_signal(gen()) == "ok"


def test_other_fields_excluded() -> None:
    """Other fields like first_token_ms are excluded from the decision."""
    rows = [
        {
            "first_token_ms": 5000,
            "first_word_ms": 100,
            "prompt": "test",
        }
    ]
    assert slot_evidence.chat_signal(rows) == "ok"


def test_negative_value_is_unknown() -> None:
    """Negative first_word_ms values are unknown."""
    rows = [{"first_word_ms": -100}]
    assert slot_evidence.chat_signal(rows) == "unknown"
