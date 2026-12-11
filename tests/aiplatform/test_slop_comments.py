"""Tests for the comments function in slop_check (spec 17.18, phase 11.6)."""

import pytest

from aiplatform.development.slop_check import comments


def test_empty_source_returns_empty_list() -> None:
    """Empty source yields no comments."""
    assert comments("") == []


def test_simple_hash_comment() -> None:
    """A plain # comment is returned with text stripped."""
    assert comments("# hello") == [(1, "hello")]


def test_double_hash_strips_all_hashes() -> None:
    """##  x yields just x after stripping # and whitespace."""
    assert comments("##  x") == [(1, "x")]


def test_empty_hash_is_omitted() -> None:
    """A bare # with no text is left out."""
    assert comments("#") == []


def test_shebang_counts_as_comment() -> None:
    """A shebang line is treated as a comment."""
    assert comments("#!/usr/bin/env python\n") == [(1, "!/usr/bin/env python")]


def test_inline_comment_after_code() -> None:
    """An inline comment after code is captured."""
    assert comments("x = 1  # set x") == [(1, "set x")]


def test_hash_in_single_quoted_string_not_comment() -> None:
    """A # inside a single-quoted string is not a comment."""
    assert comments("s = '# not a comment'") == []


def test_hash_in_double_quoted_string_not_comment() -> None:
    """A # inside a double-quoted string is not a comment."""
    assert comments('s = "# not a comment"') == []


def test_hash_in_triple_quoted_string_not_comment() -> None:
    """A # inside a triple-quoted string is not a comment."""
    assert comments('s = """# not a comment"""') == []


def test_unterminated_triple_quote_raises() -> None:
    """An unterminated triple quote raises ValueError with 'does not parse'."""
    with pytest.raises(ValueError, match=r"^does not parse"):
        comments('s = """unterminated')


def test_bad_dedent_raises() -> None:
    """Bad dedent raises ValueError with 'does not parse'."""
    with pytest.raises(ValueError, match=r"^does not parse"):
        comments("def f():\n    pass\n  bad")


def test_unclosed_bracket_raises() -> None:
    """An unclosed bracket raises ValueError with 'does not parse'."""
    with pytest.raises(ValueError, match=r"^does not parse"):
        comments("x = [1, 2,")


def test_2000_nested_parens_raises_value_error() -> None:
    """2000 nested parentheses raise ValueError, not RecursionError."""
    with pytest.raises(ValueError, match=r"^does not parse"):
        comments("(" * 2000)


def test_multiple_comments_in_order() -> None:
    """Multiple comments are returned in line order."""
    src = "# first\nx = 1  # second\n# third\n"
    assert comments(src) == [(1, "first"), (2, "second"), (3, "third")]


def test_encoding_comment_counts() -> None:
    """An encoding declaration comment is captured."""
    assert comments("# -*- coding: utf-8 -*-") == [(1, "-*- coding: utf-8 -*-")]
