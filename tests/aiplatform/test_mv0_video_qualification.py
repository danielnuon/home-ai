"""Tests for video_probe.qualifies (Phase M0 video qualification)."""

import importlib
import sys
from math import inf, nan
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/hardware-acceptance"))
video_probe = importlib.import_module("video_probe")
qualifies = video_probe.qualifies


def _good() -> dict:
    """Return a valid set of parameters that qualifies."""
    return {
        "seconds": 5,
        "height": 720,
        "wall_s": 120.0,
        "pressure": ["normal", "normal"],
        "final_mode": "L",
        "completed": True,
    }


def test_qualifies_720p_normal() -> None:
    """A 5-second 720p render with normal pressure qualifies."""
    assert qualifies(**_good()) is True


def test_qualifies_480p_normal() -> None:
    """A 5-second 480p render with normal pressure qualifies."""
    params = _good()
    params["height"] = 480
    assert qualifies(**params) is True


def test_qualifies_warning_pressure() -> None:
    """Pressure with 'warning' is acceptable."""
    params = _good()
    params["pressure"] = ["normal", "warning", "warning"]
    assert qualifies(**params) is True


def test_qualifies_boundary_10800() -> None:
    """wall_s exactly 10800 qualifies (inclusive upper bound)."""
    params = _good()
    params["wall_s"] = 10800.0
    assert qualifies(**params) is True


def test_qualifies_just_above_10800() -> None:
    """wall_s just above 10800 does not qualify."""
    params = _good()
    params["wall_s"] = 10800.001
    assert qualifies(**params) is False


def test_qualifies_nan_wall_s() -> None:
    """NaN wall_s is rejected."""
    params = _good()
    params["wall_s"] = nan
    assert qualifies(**params) is False


def test_qualifies_inf_wall_s() -> None:
    """Infinite wall_s is rejected."""
    params = _good()
    params["wall_s"] = inf
    assert qualifies(**params) is False


def test_qualifies_zero_wall_s() -> None:
    """Zero wall_s is rejected (must be positive)."""
    params = _good()
    params["wall_s"] = 0.0
    assert qualifies(**params) is False


def test_qualifies_negative_wall_s() -> None:
    """Negative wall_s is rejected."""
    params = _good()
    params["wall_s"] = -1.0
    assert qualifies(**params) is False


def test_qualifies_bool_wall_s() -> None:
    """A bool wall_s is rejected."""
    params = _good()
    params["wall_s"] = True
    assert qualifies(**params) is False


def test_qualifies_empty_pressure() -> None:
    """Empty pressure sequence is rejected."""
    params = _good()
    params["pressure"] = []
    assert qualifies(**params) is False


def test_qualifies_critical_blip() -> None:
    """A critical pressure blip rejects the render."""
    params = _good()
    params["pressure"] = ["normal", "critical", "normal"]
    assert qualifies(**params) is False


def test_qualifies_unknown_pressure() -> None:
    """Unknown pressure value rejects the render."""
    params = _good()
    params["pressure"] = ["normal", "unknown"]
    assert qualifies(**params) is False


def test_qualifies_failed_return_to_L() -> None:
    """Failed return to L mode rejects the render."""
    params = _good()
    params["final_mode"] = "M"
    assert qualifies(**params) is False


def test_qualifies_interrupted_clip() -> None:
    """Interrupted (not completed) clip rejects the render."""
    params = _good()
    params["completed"] = False
    assert qualifies(**params) is False


def test_qualifies_wrong_height() -> None:
    """Wrong height rejects the render."""
    params = _good()
    params["height"] = 1080
    assert qualifies(**params) is False


def test_qualifies_wrong_seconds_type() -> None:
    """Float seconds (not int) rejects the render."""
    params = _good()
    params["seconds"] = 5.0
    assert qualifies(**params) is False


def test_qualifies_bool_seconds() -> None:
    """Bool seconds rejects the render."""
    params = _good()
    params["seconds"] = True
    assert qualifies(**params) is False


def test_qualifies_single_pressure_sample() -> None:
    """A single pressure sample is acceptable."""
    params = _good()
    params["pressure"] = ["normal"]
    assert qualifies(**params) is True


def test_qualifies_480p_3s() -> None:
    """A 3-second 480p render qualifies."""
    params = _good()
    params["seconds"] = 3
    params["height"] = 480
    assert qualifies(**params) is True
