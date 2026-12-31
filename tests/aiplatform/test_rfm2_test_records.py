"""Tests for vulture_records, pytest_records, and PARSERS."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.jobs.scan_batch import checks
from aiplatform.jobs.scan_parse import PARSERS, pytest_records, vulture_records


class TestVultureBasic:
    """Vulture line parsing and scoring."""

    def test_vulture_100_percent_scores(self) -> None:
        """A vulture line at 100% confidence gives severity=2, confidence=5."""
        text = "src/x.py:10: UnusedVariable (100% confidence)"
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.severity == 2
        assert rec.confidence == 5
        assert rec.blast_radius == 1
        assert rec.effort == 1
        assert rec.category == "dead-code"
        assert rec.rule == "vulture:UnusedVariable"
        assert rec.title == "UnusedVariable"
        assert rec.location == "src/x.py"
        assert rec.evidence == ("UnusedVariable (100% confidence)",)

    def test_vulture_60_percent_scores(self) -> None:
        """A vulture line at 60% confidence gives severity=3, confidence=1."""
        text = "src/x.py:10: UnusedVariable (60% confidence)"
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.severity == 3
        assert rec.confidence == 1
        assert rec.blast_radius == 1
        assert rec.effort == 1

    def test_vulture_moved_line_keeps_fingerprint_and_evidence(self) -> None:
        """A moved line keeps the fingerprint and the evidence."""
        text1 = "src/x.py:10: UnusedVariable (100% confidence)"
        text2 = "src/x.py:20: UnusedVariable (100% confidence)"
        records1 = vulture_records(text1, "test-repo")
        records2 = vulture_records(text2, "test-repo")
        assert len(records1) == 1
        assert len(records2) == 1
        assert records1[0].fingerprint == records2[0].fingerprint
        assert records1[0].evidence == records2[0].evidence


class TestPytestBasic:
    """Pytest short-summary parsing."""

    def test_failed_with_message(self) -> None:
        """A FAILED line with a message produces a record."""
        text = (
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_a - assertion failed"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:test_a"
        assert rec.location == "tests/x.py"
        assert rec.category == "bug"
        assert rec.severity == 4
        assert rec.confidence == 5
        assert rec.blast_radius == 3
        assert rec.effort == 2
        assert rec.title == "tests/x.py::test_a fails"
        assert rec.detail == "assertion failed"
        assert rec.evidence == ("tests/x.py::test_a",)

    def test_failed_without_message(self) -> None:
        """A FAILED line without a message produces a record."""
        text = (
            "================ short test summary info ================\nFAILED tests/x.py::test_a"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.detail == ""
        assert rec.evidence == ("tests/x.py::test_a",)

    def test_failed_parametrized_id_with_spaces(self) -> None:
        """A parametrized id that contains spaces is handled."""
        text = (
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_a[1] - assertion failed"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:test_a[1]"
        assert rec.evidence == ("tests/x.py::test_a[1]",)

    def test_error_for_file(self) -> None:
        """An ERROR line for a file produces a record with rule pytest:collection."""
        text = "================ short test summary info ================\nERROR tests/x.py"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:collection"
        assert rec.location == "tests/x.py"
        assert rec.evidence == ("tests/x.py",)

    def test_error_with_colon(self) -> None:
        """An ERROR line with :: in the node."""
        text = (
            "================ short test summary info ================\n"
            "ERROR tests/x.py::test_b - setup error"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:test_b"
        assert rec.location == "tests/x.py"
        assert rec.evidence == ("tests/x.py::test_b",)

    def test_repeated_line(self) -> None:
        """A repeated FAILED line gives one record."""
        text = (
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_a - assertion failed\n"
            "FAILED tests/x.py::test_a - assertion failed"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1

    def test_passed_tests_no_records(self) -> None:
        """A passed-tests summary produces no records."""
        text = "1 passed in 0.01s"
        records = pytest_records(text, "test-repo")
        assert len(records) == 0

    def test_evidence_is_exactly_node_id(self) -> None:
        """The evidence of a failure is exactly the node id."""
        text = (
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_a - assertion failed"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].evidence == ("tests/x.py::test_a",)


class TestLongTruncation:
    """Long rule/title truncation with SHA-256 fingerprint."""

    def test_two_long_names_different_fingerprints(self) -> None:
        """Two 300-character test names that differ only at the end have different fingerprints."""
        name1 = "test_" + "a" * 290 + "b"
        name2 = "test_" + "a" * 290 + "c"
        text1 = (
            "================ short test summary info ================\n"
            f"FAILED tests/x.py::{name1} - msg"
        )
        text2 = (
            "================ short test summary info ================\n"
            f"FAILED tests/x.py::{name2} - msg"
        )
        records1 = pytest_records(text1, "test-repo")
        records2 = pytest_records(text2, "test-repo")
        assert len(records1) == 1
        assert len(records2) == 1
        assert records1[0].fingerprint != records2[0].fingerprint


class TestPytestHeadings:
    """Pytest heading handling and edge cases."""

    def test_missing_heading_still_works(self) -> None:
        """Without a heading, all FAILED/ERROR lines are processed."""
        text = "FAILED tests/x.py::test_a - assertion failed"
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        rec = records[0]
        assert rec.rule == "pytest:test_a"
        assert rec.detail == "assertion failed"

    def test_two_headings_only_after_last(self) -> None:
        """Only lines after the last heading are processed."""
        text = (
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_a - before heading\n"
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_b - after heading\n"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "pytest:test_b"

    def test_error_before_heading_ignored(self) -> None:
        """ERROR lines before the heading are excluded."""
        text = (
            "ERROR tests/x.py::test_a - collection error\n"
            "================ short test summary info ================\n"
            "FAILED tests/x.py::test_b - assertion failed\n"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "pytest:test_b"

    def test_5000_char_message_clipped_to_4000(self) -> None:
        """A 5000-character message produces a 4000-character detail."""
        long_msg = "x" * 5000
        text = (
            "================ short test summary info ================\n"
            f"FAILED tests/x.py::test_a - {long_msg}"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert len(records[0].detail) == 4000

    def test_600_char_node_clipped_to_500(self) -> None:
        """A 600-character node id is clipped to 500 characters."""
        long_node = "test_" + "a" * 595
        assert len(long_node) == 600
        text = (
            "================ short test summary info ================\n"
            f"FAILED tests/x.py::{long_node} - msg"
        )
        records = pytest_records(text, "test-repo")
        assert len(records) == 1
        assert len(records[0].evidence) == 1
        assert len(records[0].evidence[0]) == 500


class TestUnsafePaths:
    """Unsafe paths are dropped."""

    def test_vulture_unsafe_path(self) -> None:
        """Vulture drops lines with unsafe paths."""
        text = "../x.py:10: UnusedVariable (100% confidence)"
        records = vulture_records(text, "test-repo")
        assert len(records) == 0

    def test_vulture_unsafe_path_with_dotdot(self) -> None:
        """Vulture drops lines with .. in path."""
        text = "src/../x.py:10: UnusedVariable (100% confidence)"
        records = vulture_records(text, "test-repo")
        assert len(records) == 0

    def test_vulture_safe_path(self) -> None:
        """Vulture accepts lines with safe paths."""
        text = "src/x.py:10: UnusedVariable (100% confidence)"
        records = vulture_records(text, "test-repo")
        assert len(records) == 1


class TestPARSERS:
    """PARSERS dict contents."""

    def test_parsers_keys_match_checks(self) -> None:
        """set(PARSERS) equals the names in scan_batch.checks()."""
        expected = {c.name for c in checks()}
        assert set(PARSERS.keys()) == expected


@settings(max_examples=150)
@given(st.text(min_size=0, max_size=10000))
def test_vulture_any_text_returns_tuple(text: str) -> None:
    """Hypothesis: any text returns a tuple and never raises for vulture."""
    result = vulture_records(text, "test-repo")
    assert isinstance(result, tuple)


@settings(max_examples=150)
@given(st.text(min_size=0, max_size=10000))
def test_pytest_any_text_returns_tuple(text: str) -> None:
    """Hypothesis: any text returns a tuple and never raises for pytest."""
    result = pytest_records(text, "test-repo")
    assert isinstance(result, tuple)
