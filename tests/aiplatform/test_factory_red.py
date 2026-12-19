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


def test_nothing_failed_or_malformed_count() -> None:
    """Only a real failure count qualifies a summary for the red check."""
    for summary in ["== 2 skipped in 1s ==", "== 1 failed_extra in 1s =="]:
        assert red_ok(1, summary) == (False, "nothing failed")


def test_summary_and_reason_precedence() -> None:
    """A missing summary wins over the exit code and errors take priority over passes."""
    assert red_ok(2, "1 failed in 0.01s") == (False, "no pytest summary")
    output = "== 1 failed, 4 passed, 2 errors in 0.1s =="
    assert red_ok(2, output) == (False, "exit 2, want 1")
    assert red_ok(1, output) == (False, "2 errors")


def test_repeated_counts_cannot_hide_a_pass() -> None:
    """A second zero count must not undo a reported pass."""
    assert red_ok(1, "== 1 failed, 2 passed, 0 passed in 1s ==") == (False, "2 passed on the base")


def test_only_fully_delimited_summaries_count() -> None:
    """A fragment in captured test output cannot supersede a complete run summary."""
    for fragment in ("1 failed in 1s =", "= 1 failed in 1s", "= 1 failed ="):
        assert red_ok(1, fragment) == (False, "no pytest summary")
        assert red_ok(1, "= 1 passed in 1s =\n" + fragment) == (False, "1 passed on the base")


def test_unreadable_count_refuses_a_red_run() -> None:
    """Very long digit sequences must not abort the supervisor."""
    assert red_ok(1, "= 2 failed, " + "9" * 5000 + " passed in 1s =") == (
        False,
        "no pytest summary",
    )
