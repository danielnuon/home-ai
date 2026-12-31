"""Tests for the named-range selection helper in named_reads."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
named_reads = importlib.import_module("named_reads")


class TestSelectedNumericStart:
    """Tests for numeric start line selection."""

    def test_single_line_by_number(self) -> None:
        """Numeric start selects exactly one line."""
        text = "alpha\nbeta\ngamma\n"
        assert named_reads.selected(text, "2", "$") == "beta\n"

    def test_numeric_start_no_trailing_newline(self) -> None:
        """Numeric start works without trailing LF."""
        text = "alpha\nbeta\ngamma"
        assert named_reads.selected(text, "1", "$") == "alpha\n"

    def test_numeric_start_last_line_no_lf(self) -> None:
        """Numeric start on last line without trailing LF."""
        text = "alpha\nbeta\ngamma"
        assert named_reads.selected(text, "3", "$") == "gamma"

    def test_numeric_out_of_range(self) -> None:
        """Numeric start beyond EOF returns empty."""
        text = "alpha\nbeta\n"
        assert named_reads.selected(text, "5", "$") == ""

    def test_numeric_start_only(self) -> None:
        """Numeric start ignores last when it is also numeric."""
        text = "a\nb\nc\n"
        assert named_reads.selected(text, "2", "3") == "b\n"


class TestSelectedLiteralStart:
    """Tests for literal pattern start selection."""

    def test_startswith_match(self) -> None:
        """^ anchor matches at start of line."""
        text = "alpha\nbeta\ndef foo():\ngamma\n"
        result = named_reads.selected(text, "/^def foo(/", "$")
        assert result == "def foo():\ngamma\n"

    def test_substring_match(self) -> None:
        """Without ^, pattern matches as substring."""
        text = "alpha\n    def bar():\ngamma\n"
        result = named_reads.selected(text, "/def bar(/", "$")
        assert result == "    def bar():\ngamma\n"

    def test_same_start_end_literal_no_end_found(self) -> None:
        """Same start and end literal when end not on next line goes to EOF."""
        text = "alpha\n    def foo():\ngamma\n"
        result = named_reads.selected(text, "/def foo(/", "/def foo(/")
        # End search starts on next line; gamma doesn't match, so EOF
        assert result == "    def foo():\ngamma\n"


class TestSelectedLiteralEnd:
    """Tests for literal pattern end selection."""

    def test_end_literal_included(self) -> None:
        """End literal pattern is included in result."""
        text = "alpha\ndef start():\nbeta\ndef stop:\ngamma\n"
        result = named_reads.selected(text, "/start/", "/stop/")
        assert result == "def start():\nbeta\ndef stop:\n"

    def test_end_not_found_includes_to_eof(self) -> None:
        """No end pattern means selection to EOF."""
        text = "alpha\ndef start():\nbeta\ngamma\n"
        result = named_reads.selected(text, "/start/", "$")
        assert result == "def start():\nbeta\ngamma\n"

    def test_end_after_start_only(self) -> None:
        """End on the immediately following line."""
        text = "alpha\ndef start():\ndef stop:\ngamma\n"
        result = named_reads.selected(text, "/start/", "/stop/")
        assert result == "def start():\ndef stop:\n"


class TestEdgeCases:
    """Edge-case tests for named-range selection."""

    def test_no_match_returns_empty(self) -> None:
        """No start match returns empty string."""
        text = "alpha\nbeta\ngamma\n"
        assert named_reads.selected(text, "/notfound/", "$") == ""

    def test_crlf_lines(self) -> None:
        """CRLF line endings are handled correctly."""
        text = "alpha\r\nbeta\r\ngamma\r\n"
        result = named_reads.selected(text, "1", "$")
        assert result == "alpha\r\n"

    def test_repeated_identical_ranges(self) -> None:
        """Repeated identical ranges only match once."""
        text = "alpha\ndef foo():\nbeta\ndef foo():\ngamma\n"
        result = named_reads.selected(text, "/def foo(/", "/gamma/")
        assert result == "def foo():\nbeta\ndef foo():\ngamma\n"

    def test_same_start_and_end_literal(self) -> None:
        """Same start and end literal on adjacent lines."""
        text = "alpha\ndef foo():\ndef foo():\ngamma\n"
        result = named_reads.selected(text, "/def foo(/", "/def foo(/")
        assert result == "def foo():\ndef foo():\n"

    def test_last_line_missing_lf(self) -> None:
        """Last line without trailing LF is still selected."""
        text = "alpha\nbeta\ngamma"
        result = named_reads.selected(text, "/alpha/", "$")
        assert result == "alpha\nbeta\ngamma"


class TestValidation:
    """Tests for input validation and error handling."""

    def test_invalid_anchor_char_class(self) -> None:
        """Regex character classes like [a-z] must fail."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError):
            named_reads.selected(text, "/[a-z]/", "$")

    def test_invalid_anchor_special_chars(self) -> None:
        """Special regex chars like * ? + must fail."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError):
            named_reads.selected(text, "/def*/", "$")

    def test_invalid_anchor_empty_body(self) -> None:
        """Empty anchor body must fail."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError):
            named_reads.selected(text, "//", "$")

    def test_invalid_anchor_blank_body(self) -> None:
        """Blank anchor body must fail."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError):
            named_reads.selected(text, "/   /", "$")

    def test_invalid_anchor_no_slashes(self) -> None:
        """Anchor without slash delimiters must fail."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError):
            named_reads.selected(text, "def", "$")

    def test_allowed_chars_space_hyphen_colon(self) -> None:
        """Space, hyphen and colon are allowed in anchor body."""
        text = "alpha\nmy-def: name\nbeta\n"
        result = named_reads.selected(text, "/my-def: name/", "$")
        assert result == "my-def: name\nbeta\n"

    def test_allowed_chars_parens(self) -> None:
        """Parentheses are allowed in anchor body."""
        text = "alpha\ndef start():\nbeta\n"
        result = named_reads.selected(text, "/def start()/", "$")
        assert result == "def start():\nbeta\n"

    def test_constant_error_message(self) -> None:
        """Invalid anchors raise ValueError with the constant message."""
        text = "alpha\nbeta\n"
        with pytest.raises(ValueError) as exc_info:
            named_reads.selected(text, "//", "$")
        assert str(exc_info.value) == "invalid anchor body"
