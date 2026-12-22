"""Tests for scripts/local-coder/occupancy.py gate_report rounding edge cases."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "occupancy.py"
_SPEC = importlib.util.spec_from_file_location("occupancy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
occ = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(occ)

gate_report = occ.gate_report


def _rows(n: int):
    """Yield n rows: first 200 busy (running=1, ready=3, eligible=3), rest active only."""
    for i in range(n):
        if i < 200:
            yield {"running": 1, "ready": 3, "eligible": 3}
        else:
            yield {"running": 1, "ready": 0, "eligible": 0}


def test_empty_lines() -> None:
    """Empty input returns share zero and passes False."""
    result = gate_report([])
    assert result == {"active": 0, "busy": 0, "share": 0.0, "passes": False, "skipped": 0}


def test_rounding_boundary() -> None:
    """200 busy out of 1001 active should not pass despite rounded share being 0.200."""
    for active, expected_pass in [(1001, False), (1000, True), (999, True)]:
        result = gate_report(_rows(active))
        assert result["active"] == active
        assert result["busy"] == 200
        assert result["share"] == 0.2
        assert result["passes"] is expected_pass
        assert result["skipped"] == 0
