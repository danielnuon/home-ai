"""Tests for guide_context.passages chunking and integration with search."""

import pytest

from aiplatform.jobs.guide_context import passages
from aiplatform.wayfinder import search


def test_empty_text_returns_empty_list() -> None:
    """Empty text returns []."""
    assert passages("doc", "") == []


def test_single_character() -> None:
    """A single character produces one chunk."""
    result = passages("doc", "a")
    assert len(result) == 1
    assert result[0]["content"] == "a"
    assert result[0]["title"] == "doc #1"
    assert result[0]["path"] == "doc"


def test_exactly_500_characters() -> None:
    """Exactly 500 characters produces one chunk."""
    text = "a" * 500
    result = passages("doc", text)
    assert len(result) == 1
    assert result[0]["content"] == text
    assert result[0]["title"] == "doc #1"


def test_501_characters_two_chunks() -> None:
    """501 characters produces two chunks (500 + 1)."""
    text = "a" * 501
    result = passages("doc", text)
    assert len(result) == 2
    assert result[0]["content"] == "a" * 500
    assert result[1]["content"] == "a"
    assert result[0]["title"] == "doc #1"
    assert result[1]["title"] == "doc #2"


def test_1001_characters_three_chunks() -> None:
    """1001 characters produces three chunks (500 + 500 + 1)."""
    text = "a" * 1001
    result = passages("doc", text)
    assert len(result) == 3
    assert result[0]["content"] == "a" * 500
    assert result[1]["content"] == "a" * 500
    assert result[2]["content"] == "a"


def test_non_ascii_unicode() -> None:
    """Non-ASCII characters are preserved exactly."""
    text = "héllo wörld 🌍 café"
    result = passages("doc", text)
    assert len(result) == 1
    assert result[0]["content"] == text


def test_preserves_whitespace() -> None:
    """Whitespace including newlines and tabs is preserved."""
    text = "line1\nline2\ttabbed  \n  spaces"
    result = passages("doc", text)
    assert len(result) == 1
    assert result[0]["content"] == text


def test_reconstruction() -> None:
    """Concatenating all chunk contents reproduces the original text."""
    text = "a" * 1234
    result = passages("doc", text)
    reconstructed = "".join(entry["content"] for entry in result)
    assert reconstructed == text


def test_empty_label_raises_value_error() -> None:
    """An empty label raises ValueError."""
    with pytest.raises(ValueError, match="label must not be empty"):
        passages("", "some text")


def test_query_hit_near_end_of_long_source() -> None:
    """A query whose only hit is near the end of a long source finds it."""
    # Build a 1001-char document where the unique word "UNIQUE_END"
    # appears only in the last chunk.
    prefix = "common " * 100  # fills ~600 chars
    suffix = "UNIQUE_END"
    text = prefix + suffix
    index = passages("doc", text)
    # The unique word should only be in the last chunk
    assert "UNIQUE_END" in index[-1]["content"]
    for earlier in index[:-1]:
        assert "UNIQUE_END" not in earlier["content"]
    # Search should find the last chunk
    results = search(index, "UNIQUE_END", k=1)
    assert len(results) == 1
    assert results[0]["content"] == index[-1]["content"]


def test_path_and_title_format() -> None:
    """Each entry has the correct path and title format."""
    result = passages("my-guide", "hello")
    assert result[0]["path"] == "my-guide"
    assert result[0]["title"] == "my-guide #1"


def test_multiple_chunks_titles() -> None:
    """Chunk titles are sequential 1-based."""
    text = "a" * 1500
    result = passages("doc", text)
    assert len(result) == 3
    assert result[0]["title"] == "doc #1"
    assert result[1]["title"] == "doc #2"
    assert result[2]["title"] == "doc #3"
