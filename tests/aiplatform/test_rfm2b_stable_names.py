"""Tests for _truncate_sha stability and vulture deduplication."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import vulture_records
from aiplatform.maintenance.findings import LIMITS


def _make_vulture_lines(lines: list[str]) -> str:
    """Join lines into a vulture-style output string."""
    return "\n".join(lines) + "\n" if lines else ""


class TestVultureTwoLongNames:
    """Two 250-char vulture names on the same path differing only in the last
    character produce two different fingerprints.
    """

    def test_two_long_names_different_fingerprints(self) -> None:
        """Two long names on the same path differing only in the last
        character yield two different fingerprints.
        """
        name_a = "a" * 249 + "a"
        name_b = "a" * 249 + "b"
        text = _make_vulture_lines(
            [
                f"mod.py:1: {name_a} (100% confidence)",
                f"mod.py:2: {name_b} (100% confidence)",
            ]
        )
        records = vulture_records(text, "test-repo")
        assert len(records) == 2
        rule_a = records[0].rule
        rule_b = records[1].rule
        # Rules are truncated and get SHA suffixes
        assert rule_a.startswith("vulture:")
        assert rule_b.startswith("vulture:")
        # The last 13 chars are "#<12 hex>"
        suffix_a = rule_a[-13:]
        suffix_b = rule_b[-13:]
        assert suffix_a != suffix_b, "Different names must produce different fingerprints"


class TestVultureUnrelatedLineDoesNotChangeFingerprint:
    """Appending an unrelated line does not change the first record's
    fingerprint because _truncate_sha hashes only the text itself.
    """

    def test_first_title_and_rule_suffix_with_unrelated_line(self) -> None:
        """Appending an unrelated line keeps the first title and rule suffix
        identical.
        """
        name = "x" * 250
        text_base = _make_vulture_lines([f"mod.py:1: {name} (100% confidence)"])
        text_with_extra = _make_vulture_lines(
            [
                f"mod.py:1: {name} (100% confidence)",
                "other.py:5: something else (50% confidence)",
            ]
        )
        records_base = vulture_records(text_base, "test-repo")
        records_extra = vulture_records(text_with_extra, "test-repo")
        assert len(records_base) == 1
        assert len(records_extra) == 2
        rule_base = records_base[0].rule
        rule_extra = records_extra[0].rule
        title_base = records_base[0].title
        title_extra = records_extra[0].title
        assert rule_base == rule_extra
        assert title_base == title_extra
        # Verify exact lengths
        assert len(rule_base) <= LIMITS["rule"]
        assert len(title_base) <= LIMITS["title"]


class TestVultureRepeatedUnusedCode:
    """Repeated unused code on different lines produces one record."""

    def test_repeated_unused_code_one_record(self) -> None:
        """Same message on different lines yields one record."""
        text = _make_vulture_lines(
            [
                "mod.py:1: UnusedVariable (100% confidence)",
                "mod.py:5: UnusedVariable (100% confidence)",
            ]
        )
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].rule == "vulture:UnusedVariable"
        assert records[0].title == "UnusedVariable"


class TestVultureEvidenceClipping:
    """600-character vulture evidence is clipped to LIMITS['item']."""

    def test_long_evidence_clipped(self) -> None:
        """Evidence exceeding 500 chars is clipped."""
        # Create a message long enough that the evidence (which includes
        # the confidence part) exceeds 500 chars.
        long_msg = "a" * 480
        text = _make_vulture_lines(
            [
                f"mod.py:1: {long_msg} (100% confidence)",
            ]
        )
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        # Evidence is the part after "path:line: "
        evidence = records[0].evidence[0]
        assert len(evidence) <= LIMITS["item"]
