"""Tests for the revert_plan function in merge_policy."""

import importlib.util
import sys
from pathlib import Path

import hypothesis.strategies as st
from hypothesis import given

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "merge_policy.py"
_SPEC = importlib.util.spec_from_file_location("merge_policy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mp
_SPEC.loader.exec_module(mp)

revert_plan = mp.revert_plan


def test_empty_since_green() -> None:
    """revert_plan([], {"a"}) -> ([], True)."""
    result = revert_plan([], {"a"})
    assert result == ([], True)


def test_all_in_factory() -> None:
    """revert_plan(["a", "b", "c"], {"a", "b", "c", "z"}) -> (["c", "b", "a"], False)."""
    result = revert_plan(["a", "b", "c"], {"a", "b", "c", "z"})
    assert result == (["c", "b", "a"], False)


def test_partial_in_factory() -> None:
    """revert_plan(["a", "x"], {"a"}) -> ([], True)."""
    result = revert_plan(["a", "x"], {"a"})
    assert result == ([], True)


def test_single_factory_sha() -> None:
    """A single factory sha -> (["a"], False)."""
    result = revert_plan(["a"], {"a"})
    assert result == (["a"], False)


def test_input_not_modified() -> None:
    """The input list is not modified."""
    since_green = ["a", "b", "c"]
    factory = {"a", "b", "c", "z"}
    revert_plan(since_green, factory)
    assert since_green == ["a", "b", "c"]


@given(
    s=st.lists(st.text(min_size=1, max_size=5), min_size=0, max_size=10, unique=True),
    f=st.sets(st.text(min_size=1, max_size=5), min_size=0, max_size=10),
)
def test_property(s: list[str], f: set[str]) -> None:
    """Property test for revert_plan."""
    s_list = list(s)
    result = revert_plan(s_list, f)
    if s_list and all(sha in f for sha in s_list):
        assert result == (list(reversed(s_list)), False)
    else:
        assert result == ([], True)
