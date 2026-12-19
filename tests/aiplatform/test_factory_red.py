"""Tests for the red_ok guard in diffcheck."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

red_ok = dc.red_ok


def test_three_failed_exit1():
    r"""(1, "...\n===== 3 failed in 0.1s =====\n") gives (True, "3 failed on the base")."""
    result, reason = red_ok(1, "...\n===== 3 failed in 0.1s =====\n")
    assert result is True
    assert reason == "3 failed on the base"


def test_two_failed_one_passed():
    """(1, "== 2 failed, 1 passed in 0.2s ==") gives (False, "1 passed on the base")."""
    result, reason = red_ok(1, "== 2 failed, 1 passed in 0.2s ==")
    assert result is False
    assert reason == "1 passed on the base"


def test_one_failed_one_error():
    """(1, "== 1 failed, 1 error in 0.2s ==") gives (False, "1 errors")."""
    result, reason = red_ok(1, "== 1 failed, 1 error in 0.2s ==")
    assert result is False
    assert reason == "1 errors"


def test_exit2_want1():
    """(2, "== 1 error in 0.1s ==") gives (False, "exit 2, want 1")."""
    result, reason = red_ok(2, "== 1 error in 0.1s ==")
    assert result is False
    assert reason == "exit 2, want 1"


def test_exit0_want1():
    """(0, "== 4 passed in 0.1s ==") gives (False, "exit 0, want 1")."""
    result, reason = red_ok(0, "== 4 passed in 0.1s ==")
    assert result is False
    assert reason == "exit 0, want 1"


def test_exit5_want1():
    """(5, "== no tests ran in 0.01s ==") gives (False, "exit 5, want 1")."""
    result, reason = red_ok(5, "== no tests ran in 0.01s ==")
    assert result is False
    assert reason == "exit 5, want 1"


def test_no_summary():
    """(1, "no summary here") gives (False, "no pytest summary")."""
    result, reason = red_ok(1, "no summary here")
    assert result is False
    assert reason == "no pytest summary"


def test_last_summary_line():
    """Only the last summary line counts when output holds two."""
    output = "== 1 passed in 0.1s ==\n== 3 failed in 0.2s ==\n"
    result, reason = red_ok(1, output)
    assert result is True
    assert reason == "3 failed on the base"
