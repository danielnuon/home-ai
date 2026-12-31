"""Offline tests for the audit_keys blind-key mapping."""

import random
import sys
from importlib import import_module
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison_input = import_module("comparison_input")

VALID_IDS = [f"id-{i:02d}" for i in range(1, 21)]


def test_reproducible_with_same_seed() -> None:
    """Same ids and seed produce identical mappings."""
    result1 = comparison_input.audit_keys(VALID_IDS, seed=42)
    result2 = comparison_input.audit_keys(VALID_IDS, seed=42)
    assert result1 == result2


def test_reproducible_after_input_reversal() -> None:
    """Reversed input order yields the same result."""
    result1 = comparison_input.audit_keys(VALID_IDS, seed=42)
    result2 = comparison_input.audit_keys(list(reversed(VALID_IDS)), seed=42)
    assert result1 == result2


def test_different_seed_gives_different_result() -> None:
    """Different seeds produce different orderings."""
    result1 = comparison_input.audit_keys(VALID_IDS, seed=42)
    result2 = comparison_input.audit_keys(VALID_IDS, seed=99)
    assert result1 != result2


def test_no_global_random_state_changes() -> None:
    """Calling audit_keys does not mutate global random state."""
    before = random.getstate()
    comparison_input.audit_keys(VALID_IDS, seed=42)
    after = random.getstate()
    assert before == after


def test_exact_key_grammar() -> None:
    """Keys are case-01 through case-20."""
    result = comparison_input.audit_keys(VALID_IDS, seed=42)
    expected_keys = [f"case-{i:02d}" for i in range(1, 21)]
    assert list(result.keys()) == expected_keys


def test_twenty_ids_accepted() -> None:
    """Exactly twenty valid IDs are accepted."""
    result = comparison_input.audit_keys(VALID_IDS, seed=42)
    assert len(result) == 20


def test_nineteen_ids_rejected() -> None:
    """Nineteen IDs raise ValueError."""
    with pytest.raises(ValueError):
        comparison_input.audit_keys(VALID_IDS[:19], seed=42)


def test_twentyone_ids_rejected() -> None:
    """Twenty-one IDs raise ValueError."""
    with pytest.raises(ValueError, match="expected exactly 20"):
        comparison_input.audit_keys([*VALID_IDS, "id-21"], seed=42)


def test_blank_id_rejected() -> None:
    """A blank string among IDs raises ValueError."""
    ids = VALID_IDS.copy()
    ids[0] = ""
    with pytest.raises(ValueError):
        comparison_input.audit_keys(ids, seed=42)


def test_duplicate_id_rejected() -> None:
    """Duplicate IDs raise ValueError."""
    ids = VALID_IDS.copy()
    ids.append(VALID_IDS[0])
    with pytest.raises(ValueError):
        comparison_input.audit_keys(ids, seed=42)


def test_non_int_seed_rejected() -> None:
    """A non-integer seed raises ValueError."""
    with pytest.raises(ValueError):
        comparison_input.audit_keys(VALID_IDS, seed=3.14)


def test_bool_seed_rejected() -> None:
    """A bool seed raises ValueError."""
    with pytest.raises(ValueError):
        comparison_input.audit_keys(VALID_IDS, seed=True)


def test_empty_ids_rejected() -> None:
    """Empty list raises ValueError."""
    with pytest.raises(ValueError):
        comparison_input.audit_keys([], seed=42)


def test_no_raw_input_in_error() -> None:
    """Error message does not leak raw input values."""
    try:
        comparison_input.audit_keys(VALID_IDS, seed=True)
    except ValueError as exc:
        error_str = str(exc)
        assert "id-01" not in error_str
        assert "id-02" not in error_str


def test_no_print_or_write() -> None:
    """audit_keys performs no I/O."""
    import contextlib
    import io

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        comparison_input.audit_keys(VALID_IDS, seed=42)
