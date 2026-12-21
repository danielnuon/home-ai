"""Offline tests for the split-inventory preflight validator.

Verifies ``split_errors`` from ``scripts/local-coder/verification`` against
the edge-case catalog (empty, duplicates, missing roles, wrong dependencies,
self-dependencies, blank ids, unknown roles, out-of-order iterators).
"""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
verification = importlib.import_module("verification")

split_errors = verification.split_errors


def _row(slice_id: str, role: str, task_id: str, deps: tuple[str, ...] = ()) -> tuple:
    """Build a plan row tuple."""
    return (slice_id, role, task_id, deps)


# -- empty / no rows --


def test_empty_list_returns_empty_error() -> None:
    """An empty list yields the ``empty`` error code."""
    assert split_errors([]) == ["empty"]


def test_empty_iterator_returns_empty_error() -> None:
    """An empty generator yields the ``empty`` error code."""
    assert split_errors(iter([])) == ["empty"]


# -- valid plan --


def test_valid_plan_returns_no_errors() -> None:
    """A complete valid plan returns an empty list."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == []


def test_valid_plan_with_extra_deps_returns_no_errors() -> None:
    """Extra external dependencies are allowed."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1", "ext_dep")),
        _row("s1", "code", "t3", ("t2", "ext_dep")),
    ]
    assert split_errors(rows) == []


def test_multiple_valid_slices() -> None:
    """Multiple valid slices in one plan."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
        _row("s2", "interface", "t4"),
        _row("s2", "tests", "t5", ("t4",)),
        _row("s2", "code", "t6", ("t5",)),
    ]
    assert split_errors(rows) == []


# -- blank slice_id --


def test_blank_slice_id() -> None:
    """A blank slice_id produces the ``slice_id`` error.

    The row is skipped so the slice lacks an interface role,
    which also triggers ``missing``.
    """
    rows = [
        _row("", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["missing", "slice_id"]


# -- blank task_id --


def test_blank_task_id() -> None:
    """A blank task_id produces the ``task_id`` error.

    The row is skipped so the slice lacks an interface role,
    which also triggers ``missing``.
    """
    rows = [
        _row("s1", "interface", ""),
        _row("s1", "tests", "t2", ("",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["missing", "task_id"]


# -- duplicate task_id --


def test_duplicate_task_id() -> None:
    """A duplicate task_id produces the ``task_id`` error.

    The duplicate row is skipped so the slice lacks a tests role,
    which also triggers ``missing``.
    """
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t1", ("t1",)),
        _row("s1", "code", "t3", ("t1",)),
    ]
    assert split_errors(rows) == ["missing", "task_id"]


# -- unknown role --


def test_unknown_role() -> None:
    """An unknown role produces the ``role`` error."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
        _row("s2", "reviewer", "t4"),
    ]
    assert split_errors(rows) == ["role"]


# -- repeated role per slice --


def test_repeated_role_per_slice() -> None:
    """A repeated role within a slice produces the ``role`` error."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "interface", "t2"),
        _row("s1", "tests", "t3", ("t1",)),
        _row("s1", "code", "t4", ("t3",)),
    ]
    assert split_errors(rows) == ["role"]


# -- missing role --


def test_missing_interface_role() -> None:
    """Missing interface role produces the ``missing`` error."""
    rows = [
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["missing"]


def test_missing_tests_role() -> None:
    """Missing tests role produces the ``missing`` error."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "code", "t3", ("t1",)),
    ]
    assert split_errors(rows) == ["missing"]


def test_missing_code_role() -> None:
    """Missing code role produces the ``missing`` error."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
    ]
    assert split_errors(rows) == ["missing"]


# -- self dependency --


def test_self_dependency() -> None:
    """A self-dependency produces the ``dependency`` error."""
    rows = [
        _row("s1", "interface", "t1", ("t1",)),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["dependency"]


# -- wrong dependency (tests not on interface) --


def test_tests_not_on_interface() -> None:
    """Tests must directly depend on their interface task."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t3",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["dependency"]


# -- wrong dependency (code not on tests) --


def test_code_not_on_tests() -> None:
    """Code must directly depend on its tests task."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t1",)),
    ]
    assert split_errors(rows) == ["dependency"]


# -- cross-slice ordering --


def test_cross_slice_valid() -> None:
    """Cross-slice references are allowed as external deps."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
        _row("s2", "interface", "t4"),
        _row("s2", "tests", "t5", ("t4", "t3")),
        _row("s2", "code", "t6", ("t5",)),
    ]
    assert split_errors(rows) == []


# -- out-of-order valid iterator --


def test_out_of_order_valid_iterator() -> None:
    """Rows in any order should still validate correctly."""
    rows = [
        _row("s1", "code", "t3", ("t2",)),
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
    ]
    assert split_errors(rows) == []


# -- multiple errors --


def test_multiple_errors_combined() -> None:
    """Multiple distinct errors are all collected and sorted."""
    rows = [
        _row("", "interface", "t1"),
        _row("s1", "interface", "t1"),
        _row("s1", "interface", "t2"),
        _row("s1", "tests", "t3", ("t1",)),
        _row("s1", "code", "t4", ("t3",)),
    ]
    assert split_errors(rows) == ["role", "slice_id"]


# -- forward reference --


def test_forward_reference_in_deps() -> None:
    """Forward-referenced deps are allowed as external deps."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1", "external-build")),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == []


# -- duplicate role across slices is fine --


def test_same_role_across_slices() -> None:
    """The same role appearing in different slices is valid."""
    rows = [
        _row("s1", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
        _row("s2", "interface", "t4"),
        _row("s2", "tests", "t5", ("t4",)),
        _row("s2", "code", "t6", ("t5",)),
    ]
    assert split_errors(rows) == []


# -- whitespace-only IDs --


def test_whitespace_only_task_id() -> None:
    """A whitespace-only task_id produces the ``task_id`` error."""
    rows = [
        _row("s1", "interface", "   "),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["missing", "task_id"]


def test_whitespace_only_slice_id() -> None:
    """A whitespace-only slice_id produces the ``slice_id`` error."""
    rows = [
        _row("   ", "interface", "t1"),
        _row("s1", "tests", "t2", ("t1",)),
        _row("s1", "code", "t3", ("t2",)),
    ]
    assert split_errors(rows) == ["missing", "slice_id"]


# -- self-dependent single interface row --


def test_self_dependent_single_interface() -> None:
    """A single interface row with a self-dependency reports ``dependency``."""
    rows = [
        _row("s1", "interface", "t1", ("t1",)),
    ]
    assert split_errors(rows) == ["dependency", "missing"]
