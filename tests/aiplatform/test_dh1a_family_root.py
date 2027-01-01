"""Offline tests for repair_chain.lineage_root (dh1a-family-root)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
repair_chain = __import__("importlib").import_module("repair_chain")

lineage_root = repair_chain.lineage_root


def test_generator():
    """Yield links from a generator instead of a list."""

    def gen():
        yield ("b", "a")
        yield ("c", "b")

    assert lineage_root("c", gen()) == "a"


def test_two_split_siblings():
    """Two split halves share the same parent; both trace to it."""
    links = [("split-a", "parent"), ("split-b", "parent")]
    assert lineage_root("split-a", links) == "parent"
    assert lineage_root("split-b", links) == "parent"


def test_repaired_split():
    """A repaired split traces through multiple generations to the root."""
    links = [
        ("c", "b"),
        ("b", "a"),
        ("a", "root"),
    ]
    assert lineage_root("c", links) == "root"


def test_repeated_link():
    """Exact repeated edges are idempotent."""
    links = [("b", "a"), ("b", "a")]
    assert lineage_root("b", links) == "a"


def test_empty():
    """No links: the task is its own root."""
    assert lineage_root("solo", []) == "solo"


def test_multiple_families():
    """Independent chains each resolve to their own root."""
    links = [
        ("x2", "x1"),
        ("y2", "y1"),
    ]
    assert lineage_root("x2", links) == "x1"
    assert lineage_root("y2", links) == "y1"


def test_disconnected_cycle():
    """A cycle in a disconnected component raises ValueError."""
    links = [
        ("a", "b"),
        ("b", "c"),
        ("c", "a"),
        ("d", "e"),
    ]
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("d", links)


def test_conflicting_parents():
    """A child with two different parents raises ValueError."""
    links = [("b", "x"), ("b", "y")]
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("b", links)


def test_wrong_order():
    """Tracing from a child that is only listed as a parent works."""
    links = [("b", "a")]
    assert lineage_root("a", links) == "a"


def test_bad_types():
    """Non-string values or wrong tuple shape raise ValueError."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root(123, [])
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", [("a", 1)])
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", ["bad"])


def test_invalid_ids():
    """Invalid id format raises ValueError."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("Bad-Id", [])
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", [("a", "bad id")])
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root(
            "a", [("a", "12345678901234567890123456789012345678901234567890123456789012345")]
        )


def test_self_loop():
    """A self-loop raises ValueError."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", [("a", "a")])


def test_cycle():
    """A cycle in the chain raises ValueError."""
    links = [("b", "a"), ("a", "b")]
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", links)


def test_2500_link_path():
    """A 2500-link chain resolves quickly without recursion."""
    links = [(f"t{i + 1}", f"t{i}") for i in range(2500)]
    assert lineage_root("t2500", links) == "t0"


def test_invalid_container_none():
    """Invalid container None raises ValueError with exact text."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", None)


def test_invalid_container_int():
    """Invalid container int raises ValueError with exact text."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", 42)


def test_invalid_container_empty_str():
    """Invalid container empty str raises ValueError with exact text."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", "")


def test_invalid_container_bytes():
    """Invalid container bytes raises ValueError with exact text."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", b"")


def test_invalid_container_mapping():
    """Invalid container mapping raises ValueError with exact text."""
    with pytest.raises(ValueError, match="invalid repair chain"):
        lineage_root("a", {})


def test_synthetic_marker_invalid_id():
    """Passing a synthetic marker string as invalid id raises ValueError with exact text."""
    marker = "SYNTHETIC_SECRET_MARKER_XYZ"
    with pytest.raises(ValueError, match="invalid repair chain") as exc_info:
        lineage_root(marker, [])
    assert str(exc_info.value) == "invalid repair chain"


def test_error_no_secret_marker():
    """Error message does not contain synthetic secret markers."""
    secret_marker = "SYNTHETIC_SECRET_MARKER_XYZ"
    with pytest.raises(ValueError) as exc_info:
        lineage_root("Bad-Id", [])
    assert secret_marker not in str(exc_info.value)


def test_family_action_invalid_task_id_in_action():
    """An action whose task id is not a valid id raises ValueError."""
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, [], [("Bad Id", "x", "split")])


def test_family_action_invalid_task_id_with_newline():
    """An action whose task id contains a newline raises ValueError."""
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, [], [("a\n", "x", "split")])


def test_family_action_mapping_proxy_as_links():
    """MappingProxyType as links raises ValueError."""
    import types

    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, types.MappingProxyType({}), [])


def test_family_action_mapping_proxy_as_actions():
    """MappingProxyType as actions raises ValueError."""
    import types

    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, [], types.MappingProxyType({}))


def test_family_action_links_none():
    """None as links raises ValueError."""
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, None, [])


def test_family_action_links_int():
    """Int as links raises ValueError."""
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, 42, [])


def test_family_action_links_empty_str():
    """Empty str as links raises ValueError."""
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("a", "steps", False, "", [])
