"""Offline tests for the blind-arms assignment function.

Verifies the ten-ten split, reproducibility, validation, and that the
private RNG does not leak into global state.
"""

import random
import sys
from pathlib import Path

import pytest

# Import the module under test via importlib after adjusting sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

comparison = importlib.import_module("comparison")


def _make_ids(n: int = 20) -> list[str]:
    """Return a list of *n* distinct nonblank slice IDs."""
    return [f"slice-{i:02d}" for i in range(n)]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def twenty_ids() -> list[str]:
    """Twenty distinct, nonblank public slice IDs."""
    return _make_ids(20)


# ---------------------------------------------------------------------------
# Core behaviour
# ---------------------------------------------------------------------------


def test_exact_ten_ten_split(twenty_ids: list[str]) -> None:
    """The output contains exactly ten lean and ten lifecycle entries."""
    result = comparison.assign_arms(twenty_ids, seed=42)
    lean = sum(1 for v in result.values() if v == "lean")
    lifecycle = sum(1 for v in result.values() if v == "lifecycle")
    assert lean == 10
    assert lifecycle == 10


def test_all_ids_present(twenty_ids: list[str]) -> None:
    """Every input ID appears exactly once in the result."""
    result = comparison.assign_arms(twenty_ids, seed=42)
    assert set(result.keys()) == set(twenty_ids)


def test_reversed_input_same_seed(twenty_ids: list[str]) -> None:
    """Reversing the input with the same seed yields the same mapping."""
    result_fwd = comparison.assign_arms(twenty_ids, seed=7)
    result_rev = comparison.assign_arms(list(reversed(twenty_ids)), seed=7)
    assert result_fwd == result_rev


def test_private_global_rng_unchanged(twenty_ids: list[str]) -> None:
    """The global random state is unchanged after calling assign_arms."""
    before = random.getstate()
    comparison.assign_arms(twenty_ids, seed=99)
    after = random.getstate()
    assert before == after


def test_malformed_input_too_few(twenty_ids: list[str]) -> None:
    """Fewer than twenty IDs raises ValueError."""
    with pytest.raises(ValueError, match="expected exactly 20"):
        comparison.assign_arms(twenty_ids[:19], seed=1)


def test_malformed_input_too_many(twenty_ids: list[str]) -> None:
    """More than twenty IDs raises ValueError."""
    with pytest.raises(ValueError, match="expected exactly 20"):
        comparison.assign_arms([*twenty_ids, "slice-99"], seed=1)


def test_malformed_input_duplicate(twenty_ids: list[str]) -> None:
    """Duplicate IDs raise ValueError."""
    with pytest.raises(ValueError, match="duplicate"):
        comparison.assign_arms([*twenty_ids[:19], twenty_ids[0]], seed=1)


def test_malformed_input_blank() -> None:
    """Blank string ID raises ValueError."""
    ids = [*_make_ids(19), ""]
    with pytest.raises(ValueError, match="blank"):
        comparison.assign_arms(ids, seed=1)


def test_malformed_input_non_string() -> None:
    """Non-string entry raises ValueError."""
    ids = [*_make_ids(19), 42]
    with pytest.raises(ValueError, match="all IDs must be strings"):
        comparison.assign_arms(ids, seed=1)


def test_distinct_seeds_different_mapping(twenty_ids: list[str]) -> None:
    """Different seeds produce different arm assignments."""
    result_a = comparison.assign_arms(twenty_ids, seed=1)
    result_b = comparison.assign_arms(twenty_ids, seed=2)
    # At least one ID must differ between the two mappings
    assert any(result_a[k] != result_b[k] for k in result_a)


def test_unchanged_original(twenty_ids: list[str]) -> None:
    """The input list is not mutated by assign_arms."""
    original = list(twenty_ids)
    comparison.assign_arms(twenty_ids, seed=42)
    assert twenty_ids == original


def test_property_over_int_seeds(twenty_ids: list[str]) -> None:
    """For any int seed, the result is always a valid ten-ten split."""
    for seed in range(100):
        result = comparison.assign_arms(twenty_ids, seed=seed)
        lean = sum(1 for v in result.values() if v == "lean")
        lifecycle = sum(1 for v in result.values() if v == "lifecycle")
        assert lean == 10
        assert lifecycle == 10
        assert set(result.keys()) == set(twenty_ids)


def test_userlist_input_accepted() -> None:
    """UserList input is accepted as a valid sequence."""
    from collections import UserList

    ids = UserList(_make_ids(20))
    result = comparison.assign_arms(ids, seed=42)
    assert len(result) == 20
    lean = sum(1 for v in result.values() if v == "lean")
    lifecycle = sum(1 for v in result.values() if v == "lifecycle")
    assert lean == 10
    assert lifecycle == 10


def test_whitespace_only_id_rejected() -> None:
    """Whitespace-only string ID raises ValueError."""
    ids = [*_make_ids(19), "   "]
    with pytest.raises(ValueError, match="blank"):
        comparison.assign_arms(ids, seed=1)


def test_bare_str_input_rejected() -> None:
    """Bare str input raises ValueError."""
    with pytest.raises(ValueError, match="must be a sequence"):
        comparison.assign_arms("slice-00", seed=1)


def test_bytes_input_rejected() -> None:
    """Bare bytes input raises ValueError."""
    with pytest.raises(ValueError, match="must be a sequence"):
        comparison.assign_arms(b"slice-00", seed=1)


def test_fixed_seed_known_assignment() -> None:
    """With seed=42, the sorted-then-shuffled assignment is deterministic."""
    ids = _make_ids(20)
    result = comparison.assign_arms(ids, seed=42)
    # Verify reproducibility: same input and seed always gives same result
    result2 = comparison.assign_arms(ids, seed=42)
    assert result == result2
    # Verify all IDs are present
    assert set(result.keys()) == set(ids)
    # Verify ten-ten split
    lean = sum(1 for v in result.values() if v == "lean")
    lifecycle = sum(1 for v in result.values() if v == "lifecycle")
    assert lean == 10
    assert lifecycle == 10


def test_compare_whitespace_key_rejected() -> None:
    """Whitespace-only arm key in compare raises ValueError."""
    ids = _make_ids(20)
    arms = comparison.assign_arms(ids, seed=42)
    # Replace one key with whitespace
    bad_arms = dict(arms)
    bad_arms["   "] = bad_arms.pop("slice-00")
    observations = {
        sid: {"blocking": 1, "fixes": 2, "survived": 3, "model_s": 10.0, "wall_s": 5.0}
        for sid in bad_arms
    }
    with pytest.raises(ValueError, match="blank"):
        comparison.compare(bad_arms, observations)


def test_compare_nonstring_key_rejected() -> None:
    """Non-string arm key in compare raises ValueError."""
    ids = _make_ids(20)
    arms = comparison.assign_arms(ids, seed=42)
    # Replace one key with an int
    bad_arms = dict(arms)
    bad_arms[42] = bad_arms.pop("slice-00")
    observations = {
        sid: {"blocking": 1, "fixes": 2, "survived": 3, "model_s": 10.0, "wall_s": 5.0}
        for sid in bad_arms
    }
    with pytest.raises(ValueError, match="all arm keys must be strings"):
        comparison.compare(bad_arms, observations)


def test_exact_assignment_per_half(twenty_ids: list[str]) -> None:
    """Each shuffled half maps to the correct arm label with seed=37."""
    shuffled = sorted(twenty_ids)
    rng = random.Random(37)
    rng.shuffle(shuffled)
    lean_ids = shuffled[:10]
    lifecycle_ids = shuffled[10:]
    result = comparison.assign_arms(twenty_ids, seed=37)
    for sid in lean_ids:
        assert result[sid] == "lean"
    for sid in lifecycle_ids:
        assert result[sid] == "lifecycle"
