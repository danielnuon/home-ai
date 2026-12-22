"""Tests for split_errors cycle detection in plan graphs.

Verifies that split_errors detects circular job dependencies before
the plan can stall, covering self-cycles, intra-slice cycles, and
cross-slice cycles.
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


def test_intra_slice_cycle_i_depends_on_c() -> None:
    """Interface depending on code creates a cycle: i->c->t->i."""
    rows = [
        _row("s1", "interface", "i", ("c",)),
        _row("s1", "tests", "t", ("i",)),
        _row("s1", "code", "c", ("t",)),
    ]
    assert split_errors(rows) == ["dependency"]


def test_intra_slice_cycle_t_depends_on_c() -> None:
    """Tests depending on code creates a cycle: t->c->t."""
    rows = [
        _row("s1", "interface", "i"),
        _row("s1", "tests", "t", ("i", "c")),
        _row("s1", "code", "c", ("t",)),
    ]
    assert split_errors(rows) == ["dependency"]


def test_cross_slice_cycle() -> None:
    """Two groups cycle via interface depending on other group's code."""
    rows = [
        _row("s1", "interface", "i1", ("c2",)),
        _row("s1", "tests", "t1", ("i1",)),
        _row("s1", "code", "c1", ("t1",)),
        _row("s2", "interface", "i2", ("c1",)),
        _row("s2", "tests", "t2", ("i2",)),
        _row("s2", "code", "c2", ("t2",)),
    ]
    assert split_errors(rows) == ["dependency"]


def test_one_shot_row_generator() -> None:
    """A generator yielding rows is accepted."""

    def gen():
        yield _row("s1", "interface", "i", ("c",))
        yield _row("s1", "tests", "t", ("i",))
        yield _row("s1", "code", "c", ("t",))

    assert split_errors(gen()) == ["dependency"]


def test_positive_control_no_cycle() -> None:
    """First group's tests may depend on second group's code without cycle."""
    rows = [
        _row("s1", "interface", "i1"),
        _row("s1", "tests", "t1", ("i1", "c2")),
        _row("s1", "code", "c1", ("t1",)),
        _row("s2", "interface", "i2"),
        _row("s2", "tests", "t2", ("i2",)),
        _row("s2", "code", "c2", ("t2",)),
    ]
    assert split_errors(rows) == []


def test_external_dep_reference_allowed() -> None:
    """References to ids outside either group are allowed."""
    rows = [
        _row("s1", "interface", "i1", ("ext",)),
        _row("s1", "tests", "t1", ("i1",)),
        _row("s1", "code", "c1", ("t1",)),
    ]
    assert split_errors(rows) == []
