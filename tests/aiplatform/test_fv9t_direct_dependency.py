"""Tests proving the 'tests depends directly on its interface' rule.

Verifies that split_errors detects when a tests task does not directly
depend on its slice's interface task, even when no cycle is present.
"""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
verification = importlib.import_module("verification")

split_errors = verification.split_errors


def _row(sid: str, role: str, tid: str, deps: tuple[str, ...] = ()) -> tuple:
    """Build a plan row tuple."""
    return (sid, role, tid, deps)


def test_tests_no_deps_code_deps_on_tests():
    """Interface i (no deps), tests t (no deps), code c (depends on t)."""
    rows = [
        _row("s1", "interface", "i"),
        _row("s1", "tests", "t"),
        _row("s1", "code", "c", ("t",)),
    ]
    assert split_errors(rows) == ["dependency"]


def test_tests_deps_on_external_only():
    """Same, but t depends on 'external' only."""
    rows = [
        _row("s1", "interface", "i"),
        _row("s1", "tests", "t", ("external",)),
        _row("s1", "code", "c", ("t",)),
    ]
    assert split_errors(rows) == ["dependency"]


def test_tests_deps_on_interface():
    """Same, but t depends on i."""
    rows = [
        _row("s1", "interface", "i"),
        _row("s1", "tests", "t", ("i",)),
        _row("s1", "code", "c", ("t",)),
    ]
    assert split_errors(rows) == []


def test_cross_slice_tests_deps_on_first_slice_interface():
    """Two slices: second slice's tests depends on first slice's interface only."""
    rows = [
        _row("s1", "interface", "i1"),
        _row("s1", "tests", "t1"),
        _row("s1", "code", "c1", ("t1",)),
        _row("s2", "interface", "i2"),
        _row("s2", "tests", "t2", ("i1",)),
        _row("s2", "code", "c2", ("t2",)),
    ]
    assert split_errors(rows) == ["dependency"]
