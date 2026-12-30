"""Tests for the 8192-character raw line limit for mypy and vulture."""

from __future__ import annotations

from aiplatform.jobs.scan_parse import mypy_records, vulture_records

# Mypy format: "path:line: error: message [code]"
# Prefix = 22 chars, suffix = 7 chars, message = 8163 chars => 8192 total
MYPY_PREFIX = "src/test.py:1: error: "
MYPY_SUFFIX = " [E501]"
MYPY_MSG_8192 = "x" * 8163
MYPY_LINE_8192 = MYPY_PREFIX + MYPY_MSG_8192 + MYPY_SUFFIX  # 8192
MYPY_LINE_8193 = MYPY_PREFIX + "x" * 8164 + MYPY_SUFFIX  # 8193

# Vulture format: "path:line: message (N% confidence)"
# Prefix = 15 chars, suffix = 18 chars, message = 8159 chars => 8192 total
VULTURE_PREFIX = "src/test.py:1: "
VULTURE_SUFFIX = " (100% confidence)"
VULTURE_MSG_8192 = "y" * 8159
VULTURE_LINE_8192 = VULTURE_PREFIX + VULTURE_MSG_8192 + VULTURE_SUFFIX  # 8192
VULTURE_LINE_8193 = VULTURE_PREFIX + "y" * 8160 + VULTURE_SUFFIX  # 8193

# Valid short lines for neighbor tests
MYPY_SHORT = "src/test.py:2: error: short message [E501]"
VULTURE_SHORT = "src/test.py:2: Short message (100% confidence)"


def _make_lines(lines: list[str]) -> str:
    """Join lines into a single newline-separated string."""
    return "\n".join(lines) + "\n" if lines else ""


class TestMypy8192:
    """Mypy raw line limit at exactly 8192 characters."""

    def test_mypy_accepted_at_8192(self) -> None:
        """A mypy line of exactly 8192 characters is accepted."""
        text = _make_lines([MYPY_LINE_8192])
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].location == "src/test.py"
        assert records[0].rule == "mypy:E501"

    def test_mypy_dropped_at_8193(self) -> None:
        """A mypy line of 8193 characters is dropped."""
        text = _make_lines([MYPY_LINE_8193])
        records = mypy_records(text, "test-repo")
        assert len(records) == 0

    def test_mypy_with_30000_leading_spaces(self) -> None:
        """A mypy line with 30000 leading spaces is dropped (exceeds 8192)."""
        padded = " " * 30000 + MYPY_LINE_8192
        text = _make_lines([padded])
        records = mypy_records(text, "test-repo")
        assert len(records) == 0

    def test_mypy_neighbor_after_long_line(self) -> None:
        """A valid neighbor line after a long line stays intact."""
        text = _make_lines([MYPY_LINE_8193, MYPY_SHORT])
        records = mypy_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].location == "src/test.py"


class TestVulture8192:
    """Vulture raw line limit at exactly 8192 characters."""

    def test_vulture_accepted_at_8192(self) -> None:
        """A vulture line of exactly 8192 characters is accepted."""
        text = _make_lines([VULTURE_LINE_8192])
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].location == "src/test.py"
        assert records[0].category == "dead-code"

    def test_vulture_dropped_at_8193(self) -> None:
        """A vulture line of 8193 characters is dropped."""
        text = _make_lines([VULTURE_LINE_8193])
        records = vulture_records(text, "test-repo")
        assert len(records) == 0

    def test_vulture_with_30000_leading_spaces(self) -> None:
        """A vulture line with 30000 leading spaces is dropped (exceeds 8192)."""
        padded = " " * 30000 + VULTURE_LINE_8192
        text = _make_lines([padded])
        records = vulture_records(text, "test-repo")
        assert len(records) == 0

    def test_vulture_neighbor_after_long_line(self) -> None:
        """A valid neighbor line after a long line stays intact."""
        text = _make_lines([VULTURE_LINE_8193, VULTURE_SHORT])
        records = vulture_records(text, "test-repo")
        assert len(records) == 1
        assert records[0].location == "src/test.py"
