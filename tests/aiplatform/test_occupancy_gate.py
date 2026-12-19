"""Tests for scripts/local-coder/occupancy.py gate_report function."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "occupancy.py"
_SPEC = importlib.util.spec_from_file_location("occupancy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
occ = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(occ)

gate_report = occ.gate_report


def test_empty_lines() -> None:
    """No lines returns the default empty report."""
    result = gate_report([])
    assert result == {"active": 0, "busy": 0, "share": 0.0, "passes": False, "skipped": 0}


def test_idle_lines_not_active() -> None:
    """Idle lines (running 0, ready 0) are not active."""
    lines = [
        {"running": 0, "ready": 0, "eligible": 0},
        {"running": 0, "ready": 0, "eligible": 5},
    ]
    result = gate_report(lines)
    assert result["active"] == 0
    assert result["busy"] == 0
    assert result["skipped"] == 0


def test_passes_with_enough_eligible() -> None:
    """10 active lines, 2 with eligible == MIN_ELIGIBLE: share 0.2, so it passes."""
    lines = [
        {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE},
        {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE},
    ] + [{"running": 1, "ready": 0, "eligible": 0} for _ in range(8)]
    result = gate_report(lines)
    assert result["active"] == 10
    assert result["busy"] == 2
    assert result["share"] == 0.2
    assert result["passes"] is True


def test_fails_with_one_busy() -> None:
    """10 active lines, 1 busy: it does not pass."""
    lines = [
        {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE},
    ] + [{"running": 1, "ready": 0, "eligible": 0} for _ in range(9)]
    result = gate_report(lines)
    assert result["active"] == 10
    assert result["busy"] == 1
    assert result["share"] == 0.1
    assert result["passes"] is False


def test_busy_requires_min_eligible() -> None:
    """A busy line needs eligible >= MIN_ELIGIBLE; MIN_ELIGIBLE - 1 is not busy."""
    lines = [
        {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE - 1},
    ]
    result = gate_report(lines)
    assert result["active"] == 1
    assert result["busy"] == 0


def test_skipped_lines() -> None:
    """Lines missing eligible, with ready as string, or running as bool are skipped."""
    lines = [
        {"running": 1, "ready": 1},
        {"running": 1, "ready": "3", "eligible": 1},
        {"running": True, "ready": 1, "eligible": 1},
    ]
    result = gate_report(lines)
    assert result["skipped"] == 3
    assert result["active"] == 0
    assert result["busy"] == 0


def test_share_rounded_to_3_places() -> None:
    """1 busy out of 3 active gives share 0.333."""
    lines = [
        {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE},
        {"running": 1, "ready": 0, "eligible": 0},
        {"running": 1, "ready": 0, "eligible": 0},
    ]
    result = gate_report(lines)
    assert result["share"] == 0.333


def test_generator_of_lines() -> None:
    """A generator of lines works."""

    def gen():
        yield {"running": 1, "ready": 0, "eligible": occ.MIN_ELIGIBLE}
        yield {"running": 1, "ready": 0, "eligible": 0}

    result = gate_report(gen())
    assert result["active"] == 2
    assert result["busy"] == 1
    assert result["share"] == 0.5
    assert result["passes"] is True
