"""Tests for the signatures function in scripts/local-coder/repo_map.py."""

import keyword
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

import repo_map  # noqa: E402

# --- Test 1: documented function, undocumented function, class with documented
# methods and __init__, private names ---


def test_expected_lines_source_order() -> None:
    """A module with documented/undocumented functions, a class with documented
    method and __init__, and private names gives exactly the expected lines.
    """
    source = '''\
def hello(a, b=1):
    """Say hello."""
    pass


def _private():
    pass


def world(*args, c, **kw):
    pass


class MyClass:
    """A class."""

    def __init__(self, x):
        """Init with x."""
        self.x = x

    def method(self, a, b):
        """Do stuff."""
        pass

    async def async_method(self, *args, c, **kw):
        """Async stuff."""
        pass


def _nested_private():
    pass
'''
    expected = [
        "def hello(a, b)  # Say hello.",
        "def world(*args, c, **kw)",
        "class MyClass  # A class.",
        "    def method(a, b)  # Do stuff.",
        "    async def async_method(*args, c, **kw)  # Async stuff.",
    ]
    result = repo_map.signatures(source)
    assert result == expected


# --- Test 2: Parameters ---


def test_param_formatting() -> None:
    """'def f(a, b=1, *args, c, **kw)' gives 'def f(a, b, *args, c, **kw)'."""
    source = "def f(a, b=1, *args, c, **kw):\n    pass\n"
    result = repo_map.signatures(source)
    assert result == ["def f(a, b, *args, c, **kw)"]


def test_method_drops_self() -> None:
    """A method drops self."""
    source = """\
class C:
    def method(self, a, b):
        pass
"""
    result = repo_map.signatures(source)
    assert result == ["class C", "    def method(a, b)"]


def test_classmethod_drops_cls() -> None:
    """A classmethod drops cls."""
    source = """\
class C:
    @classmethod
    def cls_method(cls, y):
        pass
"""
    result = repo_map.signatures(source)
    assert result == ["class C", "    def cls_method(y)"]


def test_keyword_only_without_args() -> None:
    """Keyword-only without *args shows '*,'."""
    source = "def f(a, *, b, c):\n    pass\n"
    result = repo_map.signatures(source)
    assert result == ["def f(a, *, b, c)"]


# --- Test 3: async def ---


def test_async_def() -> None:
    """async def gives an 'async def' line."""
    source = "async def my_async(a, b):\n    pass\n"
    result = repo_map.signatures(source)
    assert result == ["async def my_async(a, b)"]


# --- Test 4: Only first docstring line, no nested functions ---


def test_only_first_docstring_line() -> None:
    """Only the first docstring line is used, stripped."""
    source = '''\
def f():
    """First line.
    Second line.
    Third line."""
    pass
'''
    result = repo_map.signatures(source)
    assert result == ["def f()  # First line."]


def test_no_nested_functions() -> None:
    """Nested functions inside functions are not listed."""
    source = '''\
def outer():
    """Outer doc."""
    def inner():
        """Inner doc."""
        pass
    pass
'''
    result = repo_map.signatures(source)
    assert result == ["def outer()  # Outer doc."]


# --- Test 5: Invalid source raises SyntaxError ---


def test_invalid_source_syntax_error() -> None:
    """Invalid source raises SyntaxError."""
    with pytest.raises(SyntaxError):
        repo_map.signatures("def foo(")


# --- Test 6: Hypothesis property ---


@settings(max_examples=100)
@given(
    st.from_regex(r"[a-zA-Z_][a-zA-Z0-9_]*", fullmatch=True).filter(
        lambda n: not n.startswith("_") and not keyword.iskeyword(n)
    )
)
def test_hypothesis_simple_name(name: str) -> None:
    """For generated valid identifiers not starting with '_',
    'def <name>(): pass' gives ['def <name>()'].
    """
    source = f"def {name}():\n    pass\n"
    result = repo_map.signatures(source)
    assert result == [f"def {name}()"]
