"""Tests for pytest_records with long failure messages and edge cases."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import pytest_records
from aiplatform.maintenance.findings import LIMITS


def _make_long_text(length: int) -> str:
    """Return a string of exactly *length* 'x' characters."""
    return "x" * length


def _make_heading() -> str:
    """Return the pytest short test summary info heading line."""
    return "================ short test summary info ================"


class TestLongPytestMessage:
    """Long pytest failure message handling and capping."""

    def test_5000_char_message_capped_in_detail(self) -> None:
        """A 5000-character failure message is capped in the detail field."""
        long_msg = _make_long_text(5000)
        text = _make_heading() + f"\nFAILED tests/example.py::test_long - {long_msg}"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:test_long"
        assert rec.location == "tests/example.py"
        assert rec.evidence == ("tests/example.py::test_long",)
        # Detail should be capped to LIMITS['detail']
        assert len(rec.detail) == LIMITS["detail"]
        # The full message is still in the evidence node (capped at LIMITS['item'])
        assert rec.evidence[0] == "tests/example.py::test_long"

    def test_5000_char_message_preserves_node_id(self) -> None:
        """The complete node id appears in evidence even with a long message."""
        long_msg = _make_long_text(5000)
        text = _make_heading() + f"\nFAILED tests/example.py::test_long - {long_msg}"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        # Node id is short, so evidence is the full node id
        assert rec.evidence == ("tests/example.py::test_long",)

    def test_long_message_neighbor_and_duplicate(self) -> None:
        """A long message with an ordinary neighbor and a duplicate yields two records."""
        long_msg = _make_long_text(5000)
        text = (
            _make_heading() + "\n"
            f"FAILED tests/example.py::test_long - {long_msg}" + "\n"
            "FAILED tests/example.py::test_neighbor - short message" + "\n"
            "FAILED tests/example.py::test_long - same long message"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 2
        # First record is the long one
        assert records[0].rule == "pytest:test_long"
        assert len(records[0].detail) == LIMITS["detail"]
        # Second record is the neighbor
        assert records[1].rule == "pytest:test_neighbor"
        assert records[1].detail == "short message"

    def test_very_long_node_id_capped_in_evidence(self) -> None:
        """A node id longer than LIMITS['item'] is capped in evidence."""
        long_node = _make_long_text(600)
        text = _make_heading() + f"\nFAILED tests/example.py::{long_node} - msg"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert len(rec.evidence[0]) == LIMITS["item"]

    def test_node_exceeds_2000_chars_is_skipped(self) -> None:
        """Nodes longer than 2000 characters are skipped entirely."""
        long_node = _make_long_text(2001)
        text = _make_heading() + f"\nFAILED tests/example.py::{long_node} - msg"
        records = pytest_records(text, "test-repo")
        assert len(records) == 0

    def test_malformed_path_no_double_colon(self) -> None:
        """A FAILED line without :: is skipped."""
        text = _make_heading() + "\nFAILED tests/example.py - no double colon"
        records = pytest_records(text, "test-repo")
        assert len(records) == 0

    def test_unrelated_prose_is_ignored(self) -> None:
        """Unrelated prose after the heading produces no records."""
        text = _make_heading() + "\nThis is just some unrelated prose" + "\n10 passed in 0.01s"
        records = pytest_records(text, "test-repo")
        assert len(records) == 0

    def test_malformed_path_with_trailing_dash(self) -> None:
        """A FAILED line that is just a path without :: is skipped."""
        text = _make_heading() + "\nFAILED tests/example.py - no node"
        records = pytest_records(text, "test-repo")
        assert len(records) == 0

    def test_error_line_with_long_message(self) -> None:
        """An ERROR line with a long message is parsed correctly."""
        long_msg = _make_long_text(5000)
        text = _make_heading() + f"\nERROR tests/example.py - {long_msg}"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:collection"
        assert rec.location == "tests/example.py"
        assert rec.evidence == ("tests/example.py",)
        assert len(rec.detail) == LIMITS["detail"]

    def test_duplicate_node_different_message_keeps_first(self) -> None:
        """Duplicate node ids keep only the first record."""
        long_msg1 = _make_long_text(5000)
        long_msg2 = _make_long_text(4999)
        text = (
            _make_heading() + "\n"
            f"FAILED tests/example.py::test_dup - {long_msg1}" + "\n"
            f"FAILED tests/example.py::test_dup - {long_msg2}"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        # The first message should be in the detail
        assert len(records[0].detail) == LIMITS["detail"]
        assert records[0].detail[:5] == "xxxxx"

    def test_relative_tmp_path_is_valid(self) -> None:
        """A relative tmp/ path is accepted by the parser."""
        text = _make_heading() + "\nFAILED tmp/test_example.py::test_tmp - temp path test"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.location == "tmp/test_example.py"
        assert rec.rule == "pytest:test_tmp"

    def test_long_message_boundary_exactly_4001(self) -> None:
        """A message of exactly 4001 characters is capped to 4000."""
        long_msg = _make_long_text(4001)
        text = _make_heading() + f"\nFAILED tests/example.py::test_boundary - {long_msg}"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert len(records[0].detail) == LIMITS["detail"]
