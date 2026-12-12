"""Edge-case tests for split_frontmatter in docs_checks."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import split_frontmatter


# ---------------------------------------------------------------------------
# 1. List values: [a, b] → list of stripped items; [] → empty list
# ---------------------------------------------------------------------------
@given(
    st.lists(
        st.text(
            min_size=1,
            alphabet=st.characters(
                blacklist_categories=["Cc", "Cs", "Zl", "Zp"],
                blacklist_characters=",#",
            ),
        ),
        min_size=1,
        max_size=5,
    )
)
@settings(max_examples=200, deadline=None)
def test_list_value_becomes_stripped_items(items: list[str]) -> None:
    """A [a, b] value becomes a list of stripped non-empty items."""
    text = "---\nkey: [" + ", ".join(items) + "]\n---\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == [item.strip() for item in items if item.strip()]
    assert body == "body"


@given(st.text(min_size=1, alphabet=st.characters(blacklist_categories=["Cc", "Cs", "Zl", "Zp"])))
@settings(max_examples=200, deadline=None)
def test_empty_list_becomes_empty_list(_seed: str) -> None:
    """An [] value becomes an empty list."""
    text = "---\nkey: []\n---\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == []
    assert body == "body"


# ---------------------------------------------------------------------------
# 2. [a, , b] drops the empty item
# ---------------------------------------------------------------------------
@given(
    st.lists(
        st.text(
            min_size=1,
            alphabet=st.characters(
                blacklist_categories=["Cc", "Cs", "Zl", "Zp"],
                blacklist_characters=",#",
            ),
        ),
        min_size=1,
        max_size=5,
    )
)
@settings(max_examples=200, deadline=None)
def test_list_with_empty_items_drops_empty(items: list[str]) -> None:
    """A [a, , b] value drops empty items between commas."""
    # Build a list with intentional empty slots
    parts: list[str] = []
    for item in items:
        parts.append(item)
        parts.append("")  # insert empty item
    parts.pop()  # remove trailing empty
    text = "---\nkey: [" + ", ".join(parts) + "]\n---\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == [item.strip() for item in items if item.strip()]
    assert body == "body"


# ---------------------------------------------------------------------------
# 3. Quoted scalars lose their quotes
# ---------------------------------------------------------------------------
@given(
    st.text(
        min_size=1,
        max_size=20,
        alphabet=st.characters(blacklist_categories=["Cc", "Cs", "P", "Zl", "Zp"]),
    )
)
@settings(max_examples=200, deadline=None)
def test_double_quoted_scalar_strips_quotes(value: str) -> None:
    r"""A "x" scalar loses its double quotes."""
    text = f'---\nkey: "{value}"\n---\nbody'
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == value
    assert body == "body"


@given(
    st.text(
        min_size=1,
        max_size=20,
        alphabet=st.characters(blacklist_categories=["Cc", "Cs", "P", "Zl", "Zp"]),
    )
)
@settings(max_examples=200, deadline=None)
def test_single_quoted_scalar_strips_quotes(value: str) -> None:
    """A 'x' scalar loses its single quotes."""
    text = f"---\nkey: '{value}'\n---\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == value
    assert body == "body"


# ---------------------------------------------------------------------------
# 4. Duplicate key returns None
# ---------------------------------------------------------------------------
def test_duplicate_key_returns_none() -> None:
    """A duplicate key causes the function to return None."""
    text = "---\nkey: value1\nkey: value2\n---\nbody"
    result = split_frontmatter(text)
    assert result is None


# ---------------------------------------------------------------------------
# 5. CRLF line endings behave correctly
# ---------------------------------------------------------------------------
def test_crlf_line_endings() -> None:
    """CRLF line endings are handled the same as LF."""
    text = "---\r\nkey: value\r\n---\r\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == "value"
    assert body == "body"


# ---------------------------------------------------------------------------
# 6. Trailing comment after a value is stripped
# ---------------------------------------------------------------------------
def test_trailing_comment_stripped() -> None:
    """A trailing # comment after a value is removed."""
    text = "---\nkey: value # this is a comment\n---\nbody"
    result = split_frontmatter(text)
    assert result is not None
    fm, body = result
    assert fm["key"] == "value"
    assert body == "body"
