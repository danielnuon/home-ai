"""Tests for new_id, digest_of and request_text in build_orders."""

import hashlib
import re
import secrets
from datetime import datetime

import pytest

from aiplatform.pipeline_engine.build_orders import (
    KINDS,
    MAX_TEXT,
    MAX_TITLE,
    ORDER_ID,
    OrderError,
    digest_of,
    new_id,
    request_text,
)


class TestNewId:
    """Tests for new_id."""

    def test_new_kind_starts_with_atlas(self):
        """New kind produces ids starting with atlas-."""
        now = datetime(2025, 1, 15, 10, 30, 0)
        result = new_id("new", now)
        assert result.startswith("atlas-")

    def test_stop_kind_starts_with_stop(self):
        """Stop kind produces ids starting with stop-."""
        now = datetime(2025, 1, 15, 10, 30, 0)
        result = new_id("stop", now)
        assert result.startswith("stop-")

    def test_matches_order_id_pattern(self):
        """Both kinds produce ids matching ORDER_ID."""
        now = datetime(2025, 1, 15, 10, 30, 0)
        for kind in KINDS:
            result = new_id(kind, now)
            assert re.fullmatch(ORDER_ID, result) is not None

    def test_two_calls_differ(self):
        """Two calls at the same time produce different ids."""
        now = datetime(2025, 1, 15, 10, 30, 0)
        call_count = [0]
        original_token_hex = secrets.token_hex

        def mock_token_hex(n):
            call_count[0] += 1
            if call_count[0] == 1:
                return "aabbcc"
            return "ddeeff"

        secrets.token_hex = mock_token_hex
        try:
            id1 = new_id("new", now)
            id2 = new_id("new", now)
            assert id1 != id2
        finally:
            secrets.token_hex = original_token_hex

    def test_timestamp_in_id(self):
        """The id contains the formatted timestamp."""
        now = datetime(2025, 1, 15, 10, 30, 0)
        result = new_id("new", now)
        expected_ts = "20250115-103000"
        assert expected_ts in result


class TestDigestOf:
    """Tests for digest_of."""

    def test_equals_sha256_computed_in_test(self):
        """digest_of equals a SHA-256 computed in the test."""
        kind = "new"
        item = "item1"
        text = "some text"
        payload = f"{kind}\n{item}\n{text}"
        expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        assert digest_of(kind, item, text) == expected

    def test_changes_when_kind_changes(self):
        """digest_of changes when the kind changes."""
        item = "item1"
        text = "some text"
        d1 = digest_of("new", item, text)
        d2 = digest_of("stop", item, text)
        assert d1 != d2

    def test_changes_when_item_changes(self):
        """digest_of changes when the item changes."""
        kind = "new"
        text = "some text"
        d1 = digest_of(kind, "item1", text)
        d2 = digest_of(kind, "item2", text)
        assert d1 != d2

    def test_changes_when_text_changes(self):
        """digest_of changes when the text changes."""
        kind = "new"
        item = "item1"
        d1 = digest_of(kind, item, "text1")
        d2 = digest_of(kind, item, "text2")
        assert d1 != d2


class TestRequestText:
    """Tests for request_text."""

    def test_basic_output(self):
        """request_text strips and formats as expected."""
        result = request_text(" Dark mode ", " Add it.\n\nDone when it shows. ")
        assert result == "# Dark mode\n\nAdd it.\n\nDone when it shows.\n"

    def test_strips_title(self):
        """request_text strips whitespace from title."""
        result = request_text("  Hello  ", "world")
        assert result == "# Hello\n\nworld\n"

    def test_strips_text(self):
        """request_text strips whitespace from text."""
        result = request_text("title", "  world  ")
        assert result == "# title\n\nworld\n"

    def test_empty_title_raises(self):
        """Empty title raises OrderError."""
        with pytest.raises(OrderError):
            request_text("   ", "some text")

    def test_empty_text_raises(self):
        """Empty text raises OrderError."""
        with pytest.raises(OrderError):
            request_text("title", "   ")

    def test_title_too_long_raises(self):
        """Title exceeding MAX_TITLE raises OrderError."""
        title = "x" * (MAX_TITLE + 1)
        with pytest.raises(OrderError):
            request_text(title, "text")

    def test_text_too_long_raises(self):
        """Text exceeding MAX_TEXT raises OrderError."""
        text = "x" * (MAX_TEXT + 1)
        with pytest.raises(OrderError):
            request_text("title", text)

    def test_title_max_length_passes(self):
        """Title at exactly MAX_TITLE passes."""
        title = "x" * MAX_TITLE
        result = request_text(title, "text")
        assert result.startswith(f"# {title}\n\n")

    def test_text_max_length_passes(self):
        """Text at exactly MAX_TEXT passes."""
        text = "x" * MAX_TEXT
        result = request_text("title", text)
        assert f"\n\n{text}\n" in result

    def test_title_with_newline_raises(self):
        """Title containing a newline raises OrderError."""
        with pytest.raises(OrderError):
            request_text("title\nwith\nnewlines", "text")

    def test_forbidden_chars_in_title(self):
        """Forbidden characters in title raise OrderError."""
        forbidden = [
            "\x00",  # U+0000
            "\u202e",  # U+202E
            "\u200b",  # U+200B
            "\u2028",  # U+2028
            "\u00ad",  # U+00AD
            "\t",  # tab
            "\r",  # carriage return
        ]
        for ch in forbidden:
            with pytest.raises(OrderError):
                request_text(f"title{ch}here", "text")

    def test_forbidden_chars_in_text(self):
        """Forbidden characters in text raise OrderError."""
        forbidden = [
            "\x00",  # U+0000
            "\u202e",  # U+202E
            "\u200b",  # U+200B
            "\u2028",  # U+2028
            "\u00ad",  # U+00AD
            "\t",  # tab
            "\r",  # carriage return
        ]
        for ch in forbidden:
            with pytest.raises(OrderError):
                request_text("title", f"text{ch}here")

    def test_newline_in_text_passes(self):
        """Newline in text is allowed."""
        result = request_text("title", "line1\nline2")
        assert result == "# title\n\nline1\nline2\n"

    def test_error_message_no_blank_word(self):
        """Error message does not contain the word blank."""
        try:
            request_text("   ", "text")
        except OrderError as e:
            assert "blank" not in str(e).lower()

    def test_error_message_no_81_or_4001(self):
        """Error message does not contain 81 or 4001."""
        try:
            request_text("x" * 81, "text")
        except OrderError as e:
            msg = str(e)
            assert "81" not in msg
            assert "4001" not in msg

    def test_error_message_no_newline_word(self):
        """Error message does not contain the word newline."""
        try:
            request_text("title\n", "text")
        except OrderError as e:
            assert "newline" not in str(e).lower()

    def test_error_message_no_forbidden_chars(self):
        """Error message does not contain the forbidden characters."""
        forbidden = [
            "\x00",
            "\u202e",
            "\u200b",
            "\u2028",
            "\u00ad",
            "\t",
            "\r",
        ]
        for ch in forbidden:
            try:
                request_text(f"title{ch}here", "text")
            except OrderError as e:
                assert ch not in str(e)
