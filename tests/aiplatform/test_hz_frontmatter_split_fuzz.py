"""Fuzz and property tests for split_frontmatter."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis import strategies as st_types

from aiplatform.development.docs_checks import split_frontmatter


def _build_fm_doc(keys: list[str], values: list[str], body: str = "") -> str:
    """Build a frontmatter document from lists of keys and values."""
    lines: list[str] = ["---"]
    for k, v in zip(keys, values, strict=False):
        lines.append(f"{k}: {v}")
    lines.append("---")
    lines.append(body)
    return "\n".join(lines)


@given(text=st.text())
@settings(max_examples=200, deadline=None)
def test_split_frontmatter_never_crashes_and_returns_valid_type(text: str) -> None:
    """Any text input yields None or a (dict, str) tuple and never raises."""
    result = split_frontmatter(text)
    if result is not None:
        assert isinstance(result, tuple)
        assert len(result) == 2
        fm, body = result
        assert isinstance(fm, dict)
        assert isinstance(body, str)


@given(text=st.text(min_size=1).filter(lambda t: not t.startswith("---")))
@settings(max_examples=200, deadline=None)
def test_no_leading_dashes_returns_none(text: str) -> None:
    """Text not starting with --- gives None."""
    result = split_frontmatter(text)
    assert result is None


def _simple_key() -> st_types.SearchStrategy[str]:
    """Generate a simple key: [a-z_]{1,12}."""
    return st.text(min_size=1, max_size=12, alphabet="abcdefghijklmnopqrstuvwxyz_")


def _simple_value() -> st_types.SearchStrategy[str]:
    """Generate a plain value: letters and digits."""
    return st.text(min_size=0, alphabet="abcdefghijklmnopqrstuvwxyz0123456789")


@given(
    keys=st.lists(_simple_key(), min_size=1, max_size=5, unique_by=lambda k: k),
    values=st.lists(_simple_value(), min_size=1, max_size=5),
    body=st.text(min_size=0, max_size=50),
)
@settings(max_examples=200, deadline=None)
def test_round_trip_simple_keys_and_values(keys: list[str], values: list[str], body: str) -> None:
    """A document built from simple keys and plain values round-trips every key, value and body."""
    doc = _build_fm_doc(keys, values, body)
    result = split_frontmatter(doc)
    assert result is not None
    fm, parsed_body = result
    for k, v in zip(keys, values, strict=False):
        assert fm[k] == v
    assert parsed_body == body


@given(
    keys=st.lists(_simple_key(), min_size=1, max_size=5, unique_by=lambda k: k),
    values=st.lists(_simple_value(), min_size=1, max_size=5),
    body=st.text(min_size=0, max_size=50),
)
@settings(max_examples=200, deadline=None)
def test_missing_closing_dashes_returns_none(keys: list[str], values: list[str], body: str) -> None:
    """A document with opening --- but no closing --- gives None."""
    lines: list[str] = ["---"]
    for k, v in zip(keys, values, strict=False):
        lines.append(f"{k}: {v}")
    lines.append(body)
    doc = "\n".join(lines)
    result = split_frontmatter(doc)
    assert result is None


@given(
    keys=st.lists(_simple_key(), min_size=1, max_size=5, unique_by=lambda k: k),
    values=st.lists(
        st.text(min_size=1, alphabet="abcdefghijklmnopqrstuvwxyz0123456789()'."),
        min_size=1,
        max_size=5,
    ),
    body=st.text(min_size=0, max_size=50),
)
@settings(max_examples=200, deadline=None)
def test_hostile_value_stays_plain_string(keys: list[str], values: list[str], body: str) -> None:
    """A value like __import__('os').system('x') stays a plain string."""
    doc = _build_fm_doc(keys, values, body)
    result = split_frontmatter(doc)
    assert result is not None
    fm, _parsed_body = result
    for k, _v in zip(keys, values, strict=False):
        assert isinstance(fm[k], str)
