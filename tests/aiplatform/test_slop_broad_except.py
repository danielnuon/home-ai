"""Tests for the broad_excepts function in slop_check."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.development.slop_check import broad_excepts


def test_broad_except_exception():
    """Except Exception: yields one finding with rule, line 3, and text."""
    source = "try:\n    x()\nexcept Exception:\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"
    assert findings[0].line == 3
    assert findings[0].text == "except Exception:"


def test_bare_except_flagged():
    """Bare except: with pass is flagged."""
    source = "try:\n    x()\nexcept:\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"
    assert findings[0].line == 3


def test_specific_except_not_flagged():
    """Except ValueError: is not flagged."""
    source = "try:\n    x()\nexcept ValueError:\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 0


def test_tuple_with_baseexception_flagged():
    """Except (ValueError, BaseException): is flagged."""
    source = "try:\n    x()\nexcept (ValueError, BaseException):\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"
    assert findings[0].line == 3


def test_builtins_exception_flagged():
    """Except builtins.Exception: is flagged."""
    source = "try:\n    x()\nexcept builtins.Exception:\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"
    assert findings[0].line == 3


def test_broad_handler_with_bare_raise_not_flagged():
    """A broad handler with bare raise is not flagged."""
    source = "try:\n    x()\nexcept Exception:\n    raise\n"
    findings = broad_excepts(source)
    assert len(findings) == 0


def test_broad_handler_with_raise_from_not_flagged():
    """A broad handler with raise X from e is not flagged."""
    source = "try:\n    x()\nexcept Exception as e:\n    raise ValueError() from e\n"
    findings = broad_excepts(source)
    assert len(findings) == 0


def test_raise_in_nested_def_does_not_count():
    """A raise only inside a nested def in the handler does not count: flagged."""
    source = "try:\n    x()\nexcept Exception:\n    def inner():\n        raise\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"


def test_raise_in_nested_class_does_not_count():
    """A raise only inside a nested class in the handler does not count: flagged."""
    source = (
        "try:\n"
        "    x()\n"
        "except Exception:\n"
        "    class Inner:\n"
        "        def method(self):\n"
        "            raise\n"
    )
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"


def test_two_handlers_in_line_order():
    """Two handlers on lines 3 and 7 come back in line order."""
    source = (
        "try:\n"
        "    x()\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    y()\n"
        "except BaseException:\n"
        "    pass\n"
    )
    findings = broad_excepts(source)
    assert len(findings) == 2
    assert findings[0].line == 3
    assert findings[1].line == 7


def test_text_includes_trailing_comment():
    """Text is the stripped except line, including a trailing comment."""
    source = "try:\n    x()\nexcept Exception:  # catch all\n    pass\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].text == "except Exception:  # catch all"


@pytest.mark.parametrize(
    "source",
    [
        "def (",
        "\x00",
        "(" * 300,
    ],
)
def test_unparseable_source_raises_value_error(source):
    """Unparseable source raises ValueError whose message starts 'does not parse'."""
    with pytest.raises(ValueError, match=r"^does not parse"):
        broad_excepts(source)


def test_logging_not_re_raising():
    """Except Exception as e: log(e) is flagged (logging is not re-raising)."""
    source = "try:\n    x()\nexcept Exception as e:\n    log(e)\n"
    findings = broad_excepts(source)
    assert len(findings) == 1
    assert findings[0].rule == "broad-except"


@given(st.text(max_size=200))
def test_hypothesis_text_returns_list_or_raises_value_error(source):
    """Hypothesis: returns a list or raises ValueError only."""
    try:
        result = broad_excepts(source)
        assert isinstance(result, list)
    except ValueError:
        pass
