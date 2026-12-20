"""Offline tests for the blinded F2 comparison after audit.

Verifies the compare function's validation, aggregation, and
keep_lifecycle decision logic.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

comparison = importlib.import_module("comparison")

_METRICS = ("blocking", "fixes", "survived", "model_s", "wall_s")


def _make_arms() -> dict[str, str]:
    """Return a valid arms mapping with 20 IDs, 10 per arm."""
    return {f"id-{i:02d}": "lean" for i in range(10)} | {
        f"id-{i:02d}": "lifecycle" for i in range(10, 20)
    }


def _make_observations(
    blocking: int = 3,
    fixes: int = 5,
    survived: int = 1,
    model_s: float = 100.0,
    wall_s: float = 200.0,
) -> dict[str, dict[str, int | float]]:
    """Return observations dict with uniform values for all 20 IDs."""
    arms = _make_arms()
    return {
        sid: {
            "blocking": blocking,
            "fixes": fixes,
            "survived": survived,
            "model_s": model_s,
            "wall_s": wall_s,
        }
        for sid in arms
    }


def _set_lifecycle_obs(
    obs: dict[str, dict[str, int | float]],
    **kwargs: int | float,
) -> None:
    """Set all lifecycle observation values from kwargs."""
    defaults = {
        "blocking": 3,
        "fixes": 5,
        "survived": 1,
        "model_s": 100.0,
        "wall_s": 200.0,
    }
    defaults.update(kwargs)
    for i in range(10, 20):
        obs[f"id-{i:02d}"] = dict(defaults)


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------


def test_arms_too_few() -> None:
    """Fewer than 20 IDs in arms raises ValueError."""
    arms = {f"id-{i:02d}": "lean" for i in range(19)}
    obs = _make_observations()
    with pytest.raises(ValueError, match="expected exactly 20"):
        comparison.compare(arms, obs)


def test_arms_too_many() -> None:
    """More than 20 IDs in arms raises ValueError."""
    arms = {f"id-{i:02d}": "lean" for i in range(21)}
    obs = _make_observations()
    with pytest.raises(ValueError, match="expected exactly 20"):
        comparison.compare(arms, obs)


def test_arms_uneven() -> None:
    """Uneven split (not 10/10) raises ValueError."""
    arms = {f"id-{i:02d}": "lean" for i in range(15)} | {
        f"id-{i:02d}": "lifecycle" for i in range(15, 20)
    }
    obs = _make_observations()
    with pytest.raises(ValueError, match="expected 10"):
        comparison.compare(arms, obs)


def test_arms_invalid_label() -> None:
    """Invalid arm label raises ValueError."""
    arms = _make_arms()
    arms["id-00"] = "invalid"
    obs = _make_observations()
    with pytest.raises(ValueError, match="invalid arm label"):
        comparison.compare(arms, obs)


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------


def test_observations_missing_id() -> None:
    """Missing observation ID raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    del obs["id-00"]
    with pytest.raises(ValueError, match="observations must have exactly"):
        comparison.compare(arms, obs)


def test_observations_extra_id() -> None:
    """Extra observation ID raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-99"] = {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 0.0, "wall_s": 0.0}
    with pytest.raises(ValueError, match="observations must have exactly"):
        comparison.compare(arms, obs)


def test_observations_missing_metric() -> None:
    """Missing metric key raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    del obs["id-00"]["blocking"]
    with pytest.raises(ValueError, match="missing metric"):
        comparison.compare(arms, obs)


def test_observations_bool_rejected() -> None:
    """Bool values are rejected for all metrics."""
    arms = _make_arms()
    for key in _METRICS:
        bad_obs = _make_observations()
        bad_obs["id-00"][key] = True
        with pytest.raises(ValueError, match="bool not allowed"):
            comparison.compare(arms, bad_obs)


def test_observations_negative_count() -> None:
    """Negative integer count raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["blocking"] = -1
    with pytest.raises(ValueError, match="nonnegative int"):
        comparison.compare(arms, obs)


def test_observations_negative_time() -> None:
    """Negative float time raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["model_s"] = -1.0
    with pytest.raises(ValueError, match="nonnegative"):
        comparison.compare(arms, obs)


def test_observations_nan() -> None:
    """NaN value raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["model_s"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        comparison.compare(arms, obs)


def test_observations_inf() -> None:
    """Inf value raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["wall_s"] = float("inf")
    with pytest.raises(ValueError, match="finite"):
        comparison.compare(arms, obs)


def test_observations_fractional_fixes_lean() -> None:
    """Fractional fixes count in lean arm raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["fixes"] = 0.5
    with pytest.raises(ValueError, match="nonnegative int"):
        comparison.compare(arms, obs)


def test_observations_fractional_fixes_lifecycle() -> None:
    """Fractional fixes count in lifecycle arm raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-10"]["fixes"] = 0.5
    with pytest.raises(ValueError, match="nonnegative int"):
        comparison.compare(arms, obs)


def test_observations_fractional_survived_lean() -> None:
    """Fractional survived count in lean arm raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-00"]["survived"] = 0.5
    with pytest.raises(ValueError, match="nonnegative int"):
        comparison.compare(arms, obs)


def test_observations_fractional_survived_lifecycle() -> None:
    """Fractional survived count in lifecycle arm raises ValueError."""
    arms = _make_arms()
    obs = _make_observations()
    obs["id-10"]["survived"] = 0.5
    with pytest.raises(ValueError, match="nonnegative int"):
        comparison.compare(arms, obs)


def test_fractional_durations_valid() -> None:
    """Fractional durations in both arms produce correct sums."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.5, wall_s=200.5)
    _set_lifecycle_obs(obs, model_s=150.5, wall_s=250.5)
    result = comparison.compare(arms, obs)
    assert result["lean"]["blocking"] == 30
    assert result["lean"]["fixes"] == 50
    assert result["lean"]["survived"] == 10
    assert result["lean"]["model_s"] == 1005.0
    assert result["lean"]["wall_s"] == 2005.0
    assert result["lifecycle"]["blocking"] == 30
    assert result["lifecycle"]["fixes"] == 50
    assert result["lifecycle"]["survived"] == 10
    assert result["lifecycle"]["model_s"] == 1505.0
    assert result["lifecycle"]["wall_s"] == 2505.0


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def test_exact_aggregates() -> None:
    """Sums are correct on invented data."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    result = comparison.compare(arms, obs)
    assert result["lean"]["blocking"] == 30
    assert result["lean"]["fixes"] == 50
    assert result["lean"]["survived"] == 10
    assert result["lean"]["model_s"] == 1000.0
    assert result["lean"]["wall_s"] == 2000.0
    assert result["lifecycle"]["blocking"] == 30
    assert result["lifecycle"]["fixes"] == 50
    assert result["lifecycle"]["survived"] == 10
    assert result["lifecycle"]["model_s"] == 1000.0
    assert result["lifecycle"]["wall_s"] == 2000.0


def test_both_zero() -> None:
    """All-zero observations produce zero sums."""
    arms = _make_arms()
    obs = _make_observations(blocking=0, fixes=0, survived=0, model_s=0.0, wall_s=0.0)
    result = comparison.compare(arms, obs)
    for arm in ("lean", "lifecycle"):
        for m in _METRICS:
            assert result[arm][m] == 0


# ---------------------------------------------------------------------------
# keep_lifecycle decision
# ---------------------------------------------------------------------------


def test_keep_lifecycle_false_same_blockers_more_cost() -> None:
    """keep_lifecycle is False when same blockers and >2x cost."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: same blocking (30), model_s = 250 -> 2500 > 2*1000
    _set_lifecycle_obs(obs, blocking=3, model_s=250.0)
    result = comparison.compare(arms, obs)
    assert result["keep_lifecycle"] is False


def test_keep_lifecycle_false_exact_double() -> None:
    """keep_lifecycle is True when lifecycle model_s is exactly 2x lean."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: same blocking (30), model_s = 200 -> 2000 == 2*1000
    _set_lifecycle_obs(obs, blocking=3, model_s=200.0)
    result = comparison.compare(arms, obs)
    # lifecycle_model_s (2000) > 2*lean_model_s (2000) is False, so keep_lifecycle is True
    assert result["keep_lifecycle"] is True


def test_keep_lifecycle_false_just_over_double() -> None:
    """keep_lifecycle is False when lifecycle model_s is just over 2x lean."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: same blocking (30), model_s = 201 -> 2010 > 2000
    _set_lifecycle_obs(obs, blocking=3, model_s=201.0)
    result = comparison.compare(arms, obs)
    assert result["keep_lifecycle"] is False


def test_keep_lifecycle_true_fewer_blockers() -> None:
    """keep_lifecycle is True when lifecycle has fewer blockers."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: blocking=2 -> 20 < 30, so condition fails
    _set_lifecycle_obs(obs, blocking=2)
    result = comparison.compare(arms, obs)
    assert result["keep_lifecycle"] is True


def test_keep_lifecycle_true_same_blockers_cheaper() -> None:
    """keep_lifecycle is True when same blockers but cheaper."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: same blocking (30), model_s = 150 -> 1500 < 2000
    _set_lifecycle_obs(obs, blocking=3, model_s=150.0)
    result = comparison.compare(arms, obs)
    assert result["keep_lifecycle"] is True


def test_keep_lifecycle_true_more_blockers_cheaper() -> None:
    """keep_lifecycle is True when more blockers but much cheaper."""
    arms = _make_arms()
    obs = _make_observations(blocking=3, fixes=5, survived=1, model_s=100.0, wall_s=200.0)
    # lifecycle: blocking=4 -> 40 >= 30, but model_s = 100 -> 1000 not > 2000
    _set_lifecycle_obs(obs, blocking=4)
    result = comparison.compare(arms, obs)
    assert result["keep_lifecycle"] is True


# ---------------------------------------------------------------------------
# Output shape
# ---------------------------------------------------------------------------


def test_output_keys() -> None:
    """Output has exactly lean, lifecycle, keep_lifecycle keys."""
    arms = _make_arms()
    obs = _make_observations()
    result = comparison.compare(arms, obs)
    assert set(result.keys()) == {"lean", "lifecycle", "keep_lifecycle"}


def test_no_extra_fields() -> None:
    """No identifiers or extra fields in output."""
    arms = _make_arms()
    obs = _make_observations()
    result = comparison.compare(arms, obs)
    for arm in ("lean", "lifecycle"):
        assert set(result[arm].keys()) == set(_METRICS)
