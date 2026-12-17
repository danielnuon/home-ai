"""Tests for forwarding_wrappers in slop_check."""

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.development.slop_check import Finding, forwarding_wrappers


def test_basic_forwarding() -> None:
    """A simple forwarding function is flagged."""
    source = "def a(x, y):\n    return g(x, y)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "a")


def test_leading_docstring_ignored() -> None:
    """A leading docstring does not prevent flagging."""
    source = 'def a(x, y):\n    """doc"""\n    return g(x, y)\n'
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "a")


def test_bare_call() -> None:
    """A bare call (no return) is flagged."""
    source = "def b(x):\n    g(x)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "b")


def test_method_self_dropped() -> None:
    """A method with self is flagged with self dropped."""
    source = "def m(self, x):\n    return self.g(x)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "m")


def test_method_cls_dropped() -> None:
    """A method with cls is flagged with cls dropped."""
    source = "def m(cls, x):\n    return cls.g(x)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "m")


def test_async_await_flagged() -> None:
    """Async with await on the call is flagged."""
    source = "async def c(x):\n    return await g(x)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 1
    assert findings[0] == Finding("forwarding-wrapper", 1, "c")


def test_async_no_await_not_flagged() -> None:
    """Async without await on the call is not flagged."""
    source = "async def c(x):\n    return g(x)\n"
    findings = forwarding_wrappers(source)
    assert len(findings) == 0


def test_not_flagged_different_order() -> None:
    """Different argument order is not flagged."""
    source = "def a(x, y):\n    return g(y, x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_extra_literal() -> None:
    """Extra literal argument is not flagged."""
    source = "def a(x, y):\n    return g(x, 1)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_keyword_arg() -> None:
    """Keyword argument is not flagged."""
    source = "def a(x, y):\n    return g(x=x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_starred() -> None:
    """Starred argument is not flagged."""
    source = "def a(x, y):\n    return g(*a)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_varargs() -> None:
    """*args parameter is not flagged."""
    source = "def a(x, *args):\n    return g(x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_kwargs() -> None:
    """**kwargs parameter is not flagged."""
    source = "def a(x, **kw):\n    return g(x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_keyword_only() -> None:
    """Keyword-only parameter is not flagged."""
    source = "def a(x, *, y):\n    return g(x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_decorator() -> None:
    """A decorated function is not flagged."""
    source = "@dec\ndef a(x):\n    return g(x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_two_statements() -> None:
    """Two statements in the body is not flagged."""
    source = "def a(x):\n    g(x)\n    h(x)\n"
    assert forwarding_wrappers(source) == []


def test_not_flagged_return_x() -> None:
    """Return x (not a call) is not flagged."""
    source = "def a(x):\n    return x\n"
    assert forwarding_wrappers(source) == []


def test_nested_functions_found() -> None:
    """Nested functions at any depth are found in line order."""
    source = """def a(x):
    return g(x)
def b(y):
    def c(z):
        return g(z)
    return g(y)
"""
    findings = forwarding_wrappers(source)
    assert len(findings) == 2
    assert findings[0] == Finding("forwarding-wrapper", 1, "a")
    assert findings[1] == Finding("forwarding-wrapper", 4, "c")


def test_unparseable_source_raises() -> None:
    """Unparseable source raises ValueError starting 'does not parse'."""
    source = "def a(x):\n    return g(x\n"
    try:
        forwarding_wrappers(source)
        raise AssertionError("Expected ValueError")
    except ValueError as exc:
        assert str(exc).startswith("does not parse")


@given(st.text(max_size=200))
def test_hypothesis_returns_list_or_raises(source: str) -> None:
    """Hypothesis: returns a list or raises ValueError only."""
    try:
        result = forwarding_wrappers(source)
        assert isinstance(result, list)
    except ValueError as exc:
        assert str(exc).startswith("does not parse")
