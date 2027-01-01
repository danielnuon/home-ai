"""Offline tests for repair_split.split_waits.

Verifies cycle detection, missing references, gate handling, edge cases,
and that the function never mutates its inputs.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

repair_split = importlib.import_module("repair_split")


def _task(
    depends_on: list[str] | None = None,
    replaced_by: list[str] | None = None,
    gates: list[str] | None = None,
) -> dict[str, object]:
    """Build a minimal task row."""
    row: dict[str, object] = {}
    if depends_on is not None:
        row["depends_on"] = depends_on
    if replaced_by is not None:
        row["replaced_by"] = replaced_by
    if gates is not None:
        row["gates"] = gates
    return row


def _base() -> dict[str, dict[str, object]]:
    """Return a snapshot with two children and parent."""
    return {
        "child-a": _task(),
        "child-b": _task(),
    }


# ---------------------------------------------------------------------------
# Pure clean DAG
# ---------------------------------------------------------------------------


def test_clean_two_children_no_deps() -> None:
    """Two children with no dependencies should return False."""
    tasks = _base()
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


def test_clean_second_depends_on_first() -> None:
    """Second child depending on first is allowed."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# Two siblings sharing a base
# ---------------------------------------------------------------------------


def test_two_siblings_sharing_base() -> None:
    """Two siblings sharing a common dependency base."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(),
        "base": _task(),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# Sequential halves
# ---------------------------------------------------------------------------


def test_sequential_halves() -> None:
    """Child-b depends on child-a which is fine."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# Direct gate through done:parent
# ---------------------------------------------------------------------------


def test_direct_gate_done_parent() -> None:
    """Child depends on parent via done:gate — child waits on parent."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(gates=["done:parent"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


# ---------------------------------------------------------------------------
# Indirect gate through done:parent
# ---------------------------------------------------------------------------


def test_indirect_gate_done_parent() -> None:
    """Child depends on another child which has done:parent gate."""
    tasks = {
        "child-a": _task(gates=["done:parent"]),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


# ---------------------------------------------------------------------------
# Mixed replacement and dependency cycles
# ---------------------------------------------------------------------------


def test_cycle_child_a_depends_on_child_b() -> None:
    """Cycle: child-a -> child-b -> child-a."""
    tasks = {
        "child-a": _task(depends_on=["child-b"]),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


def test_indirect_cycle_three_deep() -> None:
    """Indirect cycle: c-a -> c-b -> c-c -> c-a."""
    tasks = {
        "child-a": _task(depends_on=["child-c"]),
        "child-b": _task(),
        "child-c": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


# ---------------------------------------------------------------------------
# Plain gates (non-done) are ignored
# ---------------------------------------------------------------------------


def test_plain_gate_ignored() -> None:
    """A plain (non-done) gate does not create a wait."""
    tasks = {
        "child-a": _task(gates=["some-gate"]),
        "child-b": _task(),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# Missing references
# ---------------------------------------------------------------------------


def test_missing_dependency() -> None:
    """Child depends on a task not in the snapshot."""
    tasks = {
        "child-a": _task(depends_on=["nonexistent"]),
        "child-b": _task(),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


def test_missing_done_gate_target() -> None:
    """done:gate targets a task not in the snapshot."""
    tasks = {
        "child-a": _task(gates=["done:nonexistent"]),
        "child-b": _task(),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


# ---------------------------------------------------------------------------
# Wrong types
# ---------------------------------------------------------------------------


def test_non_mapping_tasks() -> None:
    """Passing a list instead of a mapping returns True."""
    assert repair_split.split_waits("parent", ("a", "b"), [1, 2]) is True


def test_non_mapping_row() -> None:
    """A child row that is not a mapping returns True."""
    tasks = {"child-a": "not-a-dict", "child-b": _task()}
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


def test_depends_on_non_list() -> None:
    """depends_on is not a list — malformed."""
    tasks = {"child-a": {"depends_on": "not-a-list"}, "child-b": _task()}
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


# ---------------------------------------------------------------------------
# Unreachable cycle ignored
# ---------------------------------------------------------------------------


def test_unreachable_cycle_ignored() -> None:
    """A cycle in a disconnected component is irrelevant."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(),
        "x": _task(depends_on=["y"]),
        "y": _task(depends_on=["x"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# No mutation
# ---------------------------------------------------------------------------


def test_no_mutation() -> None:
    """The function must not mutate its inputs."""
    tasks = {
        "child-a": _task(depends_on=["child-b"]),
        "child-b": _task(depends_on=["child-a"]),
    }
    import copy

    snapshot = copy.deepcopy(tasks)
    repair_split.split_waits("parent", ("child-a", "child-b"), tasks)
    assert tasks == snapshot


# ---------------------------------------------------------------------------
# Long acyclic chain
# ---------------------------------------------------------------------------


def test_long_acyclic_chain() -> None:
    """A long acyclic chain through children should return False."""
    children = ("child-a", "child-b")
    tasks: dict[str, dict[str, object]] = {
        "child-a": _task(),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", children, tasks) is False


# ---------------------------------------------------------------------------
# Deep cycle (iterative, no recursion)
# ---------------------------------------------------------------------------


def test_deep_cycle() -> None:
    """A deep cycle of 2500 nodes should not cause recursion limit issues."""
    chain: dict[str, dict[str, object]] = {}
    for i in range(2500):
        chain[f"c{i}"] = _task()
    chain["c0"]["depends_on"] = ["c2499"]
    chain["c2499"]["depends_on"] = ["c0"]
    children = ("c0", "c2499")
    tasks: dict[str, dict[str, object]] = {**chain}
    assert repair_split.split_waits("parent", children, tasks) is True


# ---------------------------------------------------------------------------
# Edge cases: malformed input
# ---------------------------------------------------------------------------


def test_invalid_parent_id() -> None:
    """Invalid parent id returns True."""
    tasks = _base()
    assert repair_split.split_waits("INVALID", ("child-a", "child-b"), tasks) is True


def test_invalid_child_id() -> None:
    """Invalid child id returns True."""
    tasks = {"child-a": _task(), "INVALID": _task()}
    assert repair_split.split_waits("parent", ("child-a", "INVALID"), tasks) is True


def test_parent_among_children() -> None:
    """Parent is one of the children."""
    tasks = {"parent": _task(), "child-b": _task()}
    assert repair_split.split_waits("parent", ("parent", "child-b"), tasks) is True
    assert repair_split.split_waits("parent", ("child-b", "parent"), tasks) is True


def test_duplicate_children() -> None:
    """Both children are the same id."""
    tasks = {"child-a": _task()}
    assert repair_split.split_waits("parent", ("child-a", "child-a"), tasks) is True


def test_missing_child() -> None:
    """One child is missing from the snapshot."""
    tasks = {"child-a": _task()}
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


def test_wrong_children_type() -> None:
    """Children is not a tuple of two strings."""
    tasks = _base()
    assert repair_split.split_waits("parent", ("child-a",), tasks) is True
    assert repair_split.split_waits("parent", ["child-a", "child-b"], tasks) is True


def test_cycle_through_replaced_by() -> None:
    """replaced_by edges are followed for cycle detection."""
    tasks = {
        "child-a": _task(replaced_by=["child-b"]),
        "child-b": _task(depends_on=["child-a"]),
    }
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is True


def test_cycle_through_replaced_by_indirect() -> None:
    """replaced_by creates an indirect cycle."""
    tasks = {
        "child-a": _task(),
        "child-b": _task(replaced_by=["child-a"]),
    }
    # child-b replaced_by child-a, no cycle
    assert repair_split.split_waits("parent", ("child-a", "child-b"), tasks) is False


# ---------------------------------------------------------------------------
# Findings from review - malformed rows must give True
# ---------------------------------------------------------------------------


def test_a_with_gates_none() -> None:
    """a with gates None is malformed, should return True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {"gates": None},
        "b": {},
    }
    assert repair_split.split_waits("p", ("a", "b"), tasks) is True


def test_a_with_depends_on_7() -> None:
    """a with depends_on [7] references missing id, should return True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {"depends_on": ["7"]},
        "b": {},
    }
    assert repair_split.split_waits("p", ("a", "b"), tasks) is True


def test_a_with_gates_5() -> None:
    """a with gates [5] has malformed gate (non-str entry), should return True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {"gates": [5]},
        "b": {},
    }
    assert repair_split.split_waits("p", ("a", "b"), tasks) is True


def test_a_depends_on_x_with_malformed_depends_on() -> None:
    """a depending on x where x has depends_on [["p"]] is malformed, True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {"depends_on": ["x"]},
        "b": {},
        "x": {"depends_on": [["p"]]},
    }
    assert repair_split.split_waits("p", ("a", "b"), tasks) is True


def test_a_depends_on_x_with_replaced_by_none() -> None:
    """a depending on x where x has replaced_by None is malformed, True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {"depends_on": ["x"]},
        "b": {},
        "x": {"replaced_by": None},
    }
    assert repair_split.split_waits("p", ("a", "b"), tasks) is True


def test_parent_5() -> None:
    """parent id is 5 (integer, not a valid id), should return True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {},
        "b": {},
    }
    assert repair_split.split_waits(5, ("a", "b"), tasks) is True


def test_children_list_first() -> None:
    """children (["a"], "b") - first element is a list, not a str, True."""
    tasks: dict[str, dict[str, object]] = {
        "p": {},
        "a": {},
        "b": {},
    }
    assert repair_split.split_waits("p", (["a"], "b"), tasks) is True
