"""Tests for scan_parse ruff_records and mypy_records."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs.scan_parse import mypy_records, ruff_records
from aiplatform.maintenance.findings import LIMITS


def _make_ruff_lines(lines: list[str]) -> str:
    """Join lines into a ruff-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


def _make_mypy_lines(lines: list[str]) -> str:
    """Join lines into a mypy-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


class TestRuffBasic:
    """Two ruff lines with one code in one file make one record."""

    def test_two_lines_one_code_one_file(self) -> None:
        """Two lines with the same code in the same file produce one record."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
                "a.py:2:1: E501 line too long again",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "ruff:E501"
        assert rec.location == "a.py"
        assert rec.evidence == (
            "a.py:1:1: E501 line too long",
            "a.py:2:1: E501 line too long again",
        )
        assert rec.detail == "2 places"

    def test_different_code_same_file(self) -> None:
        """Different code in the same file makes another record."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
                "a.py:2:1: F401 unused import",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 2

    def test_different_file_same_code(self) -> None:
        """Same code in different files makes another record."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
                "b.py:1:1: E501 line too long",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 2


class TestRuffLineNumbers:
    """The same input with every line number moved by 5 has the same fingerprints."""

    def test_fingerprint_stable_with_line_shift(self) -> None:
        """Shifting line numbers does not change fingerprints."""
        text1 = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
                "a.py:2:1: E501 line too long again",
            ]
        )
        text2 = _make_ruff_lines(
            [
                "a.py:6:1: E501 line too long",
                "a.py:7:1: E501 line too long again",
            ]
        )
        records1 = ruff_records(text1, "test-repo")
        records2 = ruff_records(text2, "test-repo")
        assert len(records1) == len(records2) == 1
        assert records1[0].fingerprint == records2[0].fingerprint


class TestRuffCategories:
    """S105 is security, E501 readability."""

    def test_s105_security(self) -> None:
        """S105 gets category security with scores 4,3,2,2."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: S105 password",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].category == "security"
        assert records[0].severity == 4
        assert records[0].confidence == 3
        assert records[0].blast_radius == 2
        assert records[0].effort == 2

    def test_e501_readability(self) -> None:
        """E501 gets category readability with scores 2,5,1,1."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: E501 line too long",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].category == "readability"
        assert records[0].severity == 2
        assert records[0].confidence == 5
        assert records[0].blast_radius == 1
        assert records[0].effort == 1


class TestMypyParsing:
    """A mypy error with a code, without one, and with a column all parse."""

    def test_mypy_with_code(self) -> None:
        """Mypy error with a code parses."""
        text = _make_mypy_lines(
            [
                "a.py:1: error: Incompatible types [assignment]",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "mypy:assignment"

    def test_mypy_without_code(self) -> None:
        """Mypy error without a code uses 'misc'."""
        text = _make_mypy_lines(
            [
                "a.py:1: error: Some error",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "mypy:misc"

    def test_mypy_with_column(self) -> None:
        """Mypy error with a column parses."""
        text = _make_mypy_lines(
            [
                "a.py:1:5: error: Incompatible types [assignment]",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "mypy:assignment"


class TestMypyIgnores:
    """note: lines and 'Found 3 errors' are ignored."""

    def test_note_ignored(self) -> None:
        """Mypy note lines are ignored."""
        text = _make_mypy_lines(
            [
                "a.py:1: note: This is a note",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 0

    def test_summary_ignored(self) -> None:
        """'Found 3 errors' summary line is ignored."""
        text = _make_mypy_lines(
            [
                "Found 3 errors",
            ]
        )
        records = mypy_records(text, "test-repo")
        assert len(records) == 0


class TestRuffSpecialCases:
    """[*] stripped from title; invalid-syntax handling."""

    def test_starspace_stripped(self) -> None:
        """[*] before message is removed from title."""
        text = _make_ruff_lines(
            [
                "a.py:1:1: F401 [*] unused",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].title == "unused"

    def test_invalid_syntax(self) -> None:
        """invalid-syntax is bug with rule ruff:invalid-syntax."""
        text = _make_ruff_lines(
            [
                "a.py:3:5: invalid-syntax: Expected ')'",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].category == "bug"
        assert records[0].rule == "ruff:invalid-syntax"
        assert records[0].severity == 5
        assert records[0].confidence == 5


class TestEmojiEvidence:
    """Ten 500-character evidence lines of emoji still give a record."""

    def test_emoji_evidence(self) -> None:
        """Long emoji lines produce a record with 10 evidence items."""
        emoji_line = "🔥" * 500
        lines = [f"a.py:{i}:1: E501 {emoji_line}" for i in range(1, 11)]
        text = _make_ruff_lines(lines)
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert len(records[0].evidence) == 10


class TestPathValidation:
    """Dropped: /etc/x.py and ../x.py."""

    def test_absolute_path_dropped(self) -> None:
        """Absolute path is dropped by parse_record."""
        text = _make_ruff_lines(
            [
                "/etc/x.py:1:1: E501 m",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0

    def test_parent_path_dropped(self) -> None:
        """Parent directory path is dropped by parse_record."""
        text = _make_ruff_lines(
            [
                "../x.py:1:1: E501 m",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 0


class TestLongMessage:
    """5,000-char message cut and accepted; 12 places; bidirectional override."""

    def test_long_message_cut(self) -> None:
        """A 5,000-character message is cut and accepted."""
        long_msg = "x" * 5000
        text = _make_ruff_lines(
            [
                f"a.py:1:1: E501 {long_msg}",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert len(records[0].title) <= LIMITS["title"]

    def test_twelve_places(self) -> None:
        """12 places keep 10 evidence lines and say '12 places'."""
        lines = [f"a.py:{i}:1: E501 msg{i}" for i in range(1, 13)]
        text = _make_ruff_lines(lines)
        records = ruff_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].detail == "12 places"
        assert len(records[0].evidence) == 10

    def test_bidirectional_override(self) -> None:
        """A bidirectional override in a message does not raise."""
        bidi = "\u202e"  # RTL override
        text = _make_ruff_lines(
            [
                f"a.py:1:1: E501 {bidi}message",
            ]
        )
        records = ruff_records(text, "test-repo")
        assert len(records) == 1


@settings(max_examples=150)
@given(st.text(min_size=0, max_size=10000))
def test_ruff_any_text_returns_tuple(text: str) -> None:
    """Hypothesis: any text returns a tuple and never raises for ruff."""
    result = ruff_records(text, "test-repo")
    assert isinstance(result, tuple)


@settings(max_examples=150)
@given(st.text(min_size=0, max_size=10000))
def test_mypy_any_text_returns_tuple(text: str) -> None:
    """Hypothesis: any text returns a tuple and never raises for mypy."""
    result = mypy_records(text, "test-repo")
    assert isinstance(result, tuple)
