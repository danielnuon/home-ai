"""Tests for non-finite seconds in experiment reports.

Verifies that compare raises ValueError when metric totals are infinite
or unrepresentable, and allows large finite values.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

comparison = importlib.import_module("comparison")


def _make_arms() -> dict[str, str]:
    """Return a valid arms mapping with 20 IDs, 10 per arm."""
    return {f"id-{i:02d}": "lean" for i in range(10)} | {
        f"id-{i:02d}": "lifecycle" for i in range(10, 20)
    }


def _make_obs(metric: str, value: float) -> dict[str, dict[str, int | float]]:
    """Return observations with all counts 0 and one metric set to value."""
    arms = _make_arms()
    return {
        sid: {"blocking": 0, "fixes": 0, "survived": 0, "model_s": 1.0, "wall_s": 1.0}
        | {metric: value}
        for sid in arms
    }


@pytest.mark.parametrize(
    "metric,value",
    [
        ("wall_s", 1e308),
        ("model_s", 1e308),
        ("wall_s", 10**340),
        ("model_s", 10**340),
    ],
)
def test_compare_raises_on_infinite_total(metric: str, value: float) -> None:
    """Compare raises ValueError when metric total is infinite."""
    obs = _make_obs(metric, value)
    with pytest.raises(ValueError):
        comparison.compare(_make_arms(), obs)


def test_compare_allows_one_large_value() -> None:
    """Changing one observation to 1e100 is allowed."""
    arms = _make_arms()
    obs = _make_obs("model_s", 1.0)
    obs["id-00"]["model_s"] = 1e100
    comparison.compare(arms, obs)
