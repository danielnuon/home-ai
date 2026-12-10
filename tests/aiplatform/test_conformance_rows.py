"""Tests for parse_rows in conformance.py."""

from aiplatform.development.conformance import Row, parse_rows


class TestParseRowsBasic:
    """Basic parsing tests for parse_rows."""

    def test_three_row_table_parses(self):
        """A 3-row table parses into three Row objects."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met | Benchmarks show improvement |
| Free by default | Not Applicable | Not applicable to this project |
| Fail closed | Waived | AP-123456 |
"""
        result = parse_rows(markdown)
        assert len(result) == 3
        assert result[0] == Row(
            standard="Performance per unit of hardware",
            verdict="met",
            note="Benchmarks show improvement",
        )
        assert result[1] == Row(
            standard="Free by default",
            verdict="not applicable",
            note="Not applicable to this project",
        )
        assert result[2] == Row(
            standard="Fail closed",
            verdict="waived",
            note="AP-123456",
        )

    def test_header_and_separator_skipped(self):
        """Header and separator rows are not included in the result."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met | Benchmarks show improvement |
"""
        result = parse_rows(markdown)
        assert len(result) == 1
        assert result[0].standard == "Performance per unit of hardware"

    def test_verdict_lowercased(self):
        """Verdict is lower-cased regardless of input case."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | MET | Benchmarks show improvement |
| Free by default | NOT APPLICABLE | Not applicable |
| Fail closed | Waived | AP-123456 |
"""
        result = parse_rows(markdown)
        assert result[0].verdict == "met"
        assert result[1].verdict == "not applicable"
        assert result[2].verdict == "waived"


class TestParseRowsEdgeCases:
    """Edge case tests for parse_rows."""

    def test_short_row_gets_empty_string(self):
        """A row with fewer than 3 cells gets '' for missing cells."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met |
| Free by default |
| Fail closed | Met | Extra |
"""
        result = parse_rows(markdown)
        assert len(result) == 3
        assert result[0] == Row(
            standard="Performance per unit of hardware",
            verdict="met",
            note="",
        )
        assert result[1] == Row(
            standard="Free by default",
            verdict="",
            note="",
        )
        assert result[2] == Row(
            standard="Fail closed",
            verdict="met",
            note="Extra",
        )

    def test_extra_cells_ignored(self):
        """Extra cells beyond the third are ignored."""
        markdown = """\
| Standard | Verdict | Evidence | Extra |
| --- | --- | --- | --- |
| Performance per unit of hardware | Met | Benchmarks | ignored |
"""
        result = parse_rows(markdown)
        assert len(result) == 1
        assert result[0] == Row(
            standard="Performance per unit of hardware",
            verdict="met",
            note="Benchmarks",
        )

    def test_text_after_table_not_parsed(self):
        """Lines that do not start with | end the table."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met | Benchmarks |
Some text after the table
| Free by default | Not Applicable | Not applicable |
"""
        result = parse_rows(markdown)
        assert len(result) == 1
        assert result[0].standard == "Performance per unit of hardware"

    def test_no_table_returns_empty_list(self):
        """No table returns an empty list."""
        markdown = "Just some text without any table."
        result = parse_rows(markdown)
        assert result == []

    def test_header_with_no_rows_returns_empty_list(self):
        """A Standard header with no data rows returns []."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
"""
        result = parse_rows(markdown)
        assert result == []

    def test_cell_text_containing_colon_survives(self):
        """Cell text containing : is preserved."""
        markdown = """\
| Standard | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met | http://example.com:8080 |
"""
        result = parse_rows(markdown)
        assert len(result) == 1
        assert result[0].note == "http://example.com:8080"

    def test_non_standard_header_skipped(self):
        """A table whose first header cell is not Standard is skipped."""
        markdown = """\
| Other | Verdict | Evidence |
| --- | --- | --- |
| Performance per unit of hardware | Met | Benchmarks |

| Standard | Verdict | Evidence |
| --- | --- | --- |
| Free by default | Not Applicable | Not applicable |
"""
        result = parse_rows(markdown)
        assert len(result) == 1
        assert result[0].standard == "Free by default"
