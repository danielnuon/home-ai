"""Tests for parse_open and parse_results first-content edge cases."""

import json
import tempfile

from aiplatform.web_lookup.search import parse_open, parse_results


def _write_data(data: dict) -> str:
    """Write data to a temp file and return the path."""
    path = tempfile.mktemp()
    with open(path, "w") as f:
        json.dump(data, f)
    return path


class TestParseOpenNonStringRawContent:
    """Tests for parse_open when raw_content is not a string."""

    def test_non_string_raw_content_returns_none(self) -> None:
        """parse_open with a non-string raw_content returns None."""
        data = {"results": [{"raw_content": 123}]}
        result = parse_open(data, "https://example.com/")
        assert result is None


class TestParseOpenBlankRawContent:
    """Tests for parse_open when the first string raw_content is blank."""

    def test_blank_string_raw_content_returns_none(self) -> None:
        """parse_open with a blank string raw_content returns None."""
        data = {"results": [{"raw_content": "   "}]}
        result = parse_open(data, "https://example.com/")
        assert result is None

    def test_non_string_then_blank_returns_none(self) -> None:
        """parse_open with non-string then blank string raw_content returns None."""
        data = {
            "results": [
                {"raw_content": 123},
                {"raw_content": "   "},
            ]
        }
        result = parse_open(data, "https://example.com/")
        assert result is None

    def test_non_string_blank_then_valid_returns_none(self) -> None:
        """parse_open with non-string, blank, then valid raw_content returns None."""
        data = {
            "results": [
                {"raw_content": 123},
                {"raw_content": "   "},
                {"raw_content": "valid content here"},
            ]
        }
        result = parse_open(data, "https://example.com/")
        assert result is None


class TestParseOpenFirstValidUsed:
    """Tests for parse_open using the first valid raw_content."""

    def test_first_valid_string_is_used(self) -> None:
        """parse_open uses the first valid raw_content regardless of later results."""
        data = {
            "results": [
                {"raw_content": "first valid"},
                {"raw_content": "second valid"},
            ]
        }
        result = parse_open(data, "https://example.com/")
        assert result is not None
        assert result.url == "https://example.com/"
        assert result.title == ""
        assert "first valid" in result.text
        assert "second valid" not in result.text


class TestParseResultsZeroWidthSpace:
    """Tests for parse_results with zero-width space content."""

    def test_zero_width_space_then_usable_gives_usable(self) -> None:
        """parse_results with zero-width space content followed by usable one still gives the usable page."""
        data = {
            "results": [
                {
                    "title": "First Title",
                    "content": "\u200b",
                    "url": "https://example.com/first",
                },
                {
                    "title": "Second Title",
                    "content": "Usable content here",
                    "url": "https://example.com/second",
                },
            ]
        }
        pages = parse_results(data)
        assert len(pages) == 1
        assert pages[0].title == "Second Title"
        assert "Usable content here" in pages[0].text
        assert pages[0].url == "https://example.com/second"

    def test_zero_width_space_content_only_returns_empty(self) -> None:
        """parse_results with only zero-width space content returns empty list."""
        data = {
            "results": [
                {
                    "title": "Only ZWS",
                    "content": "\u200b",
                    "url": "https://example.com/only",
                },
            ]
        }
        pages = parse_results(data)
        assert pages == []

    def test_title_and_text_verified(self) -> None:
        """parse_results verifies title and text are present and correct."""
        data = {
            "results": [
                {
                    "title": "Test Title",
                    "content": "Test content body",
                    "url": "https://example.com/test",
                },
            ]
        }
        pages = parse_results(data)
        assert len(pages) == 1
        assert pages[0].title == "Test Title"
        assert "Test content body" in pages[0].text
