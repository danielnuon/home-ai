"""What the comparison report counts as a finite number."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
report = importlib.import_module("comparison_report")


@pytest.mark.parametrize("value", [True, False, "1", None, float("nan"), float("inf"), 10**400])
def test_these_are_not_finite_numbers(value: object) -> None:
    """A flag, text, nothing, NaN, infinity and a number no float can hold are refused."""
    assert report._is_finite_value(value) is False


@pytest.mark.parametrize("value", [0, 1.5, -3])
def test_these_are_finite_numbers(value: object) -> None:
    """Ordinary numbers count."""
    assert report._is_finite_value(value) is True
