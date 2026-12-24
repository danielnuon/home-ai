"""Property tests: the parsers of planner answers never crash."""

import json
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import contextlib

import work_plan as wp

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan


def _returns_or_refuses(call):
    """Run call and pass when it returns or raises ValueError; any other error comes out."""
    with contextlib.suppress(ValueError):
        call()


VALUES = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=5,
)


@settings(max_examples=100, deadline=None)
@given(st.text())
def test_read_object_parse_requirements_parse_plan_never_crash(t: str) -> None:
    """For any text t, each parser returns or refuses."""
    _returns_or_refuses(lambda: wp.read_object(t, ("version",)))
    _returns_or_refuses(lambda: wp.parse_requirements(t, lambda _: True))
    _returns_or_refuses(lambda: wp.parse_plan(t, [], lambda _: True))


@settings(max_examples=100, deadline=None)
@given(VALUES, st.sampled_from(sorted(REQUIREMENTS)))
def test_parse_requirements_with_any_value(v, key: str) -> None:
    """For any JSON value v and any key of REQUIREMENTS, parse_requirements returns or refuses."""
    _returns_or_refuses(
        lambda: wp.parse_requirements(json.dumps({**REQUIREMENTS, key: v}), lambda _: True)
    )


@settings(max_examples=100, deadline=None)
@given(VALUES, st.sampled_from(sorted(CODE)))
def test_plan_with_any_value(v, key: str) -> None:
    """For any JSON value v and any key of CODE, plan returns or refuses."""
    _returns_or_refuses(lambda: plan({**CODE, key: v}))


@settings(max_examples=100, deadline=None)
@given(st.lists(st.text(), max_size=5))
def test_lines_returns_valid_lines(value: list) -> None:
    """When lines returns, every line is printable, not empty, short, and safe."""
    try:
        result = wp.lines(value, "x", 0, 20)
    except ValueError:
        return
    for line in result:
        assert line.isprintable()
        assert len(line) > 0
        assert len(line) <= 300
        assert not line.startswith("#")
        assert not line.startswith("---")
        assert not line.startswith("```")


@settings(max_examples=100, deadline=None)
@given(
    st.text()
    | st.sampled_from(["src/a/b.py", "src/../b.py", "src/a b.py", "src/a/b.py\n", "/src/a.py"])
)
def test_check_path_returns_valid_path(p: str) -> None:
    """When check_path returns, p is valid for code."""
    try:
        result = wp.check_path(p, "code")
    except ValueError:
        return
    assert result.startswith("src/")
    assert result.endswith(".py")
    assert ".." not in result
    assert " " not in result
    assert "\n" not in result
