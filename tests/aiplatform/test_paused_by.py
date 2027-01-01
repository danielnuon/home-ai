"""Tests for paused_by."""

from aiplatform.operations.modes import paused_by


def test_empty_dict():
    """Empty dict gives empty result."""
    assert paused_by({}) == {}


def test_no_such_mode():
    """Unknown mode key is skipped."""
    assert paused_by({"no_such_mode": True}) == {}


def test_colima_down():
    """colima_down pauses engineering and maintenance."""
    assert paused_by({"colima_down": True}) == {
        "engineering": "colima_down",
        "maintenance": "colima_down",
    }


def test_memory_warning_and_thermal_serious():
    """memory_warning and thermal_serious: first mode keeps the class."""
    assert paused_by({"memory_warning": True, "thermal_serious": True}) == {
        "background": "memory_warning",
        "personal_batch": "memory_warning",
        "selector": "thermal_serious",
    }
