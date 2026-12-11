"""Tests for the missing_sections function in docs_checks."""

from aiplatform.development.docs_checks import missing_sections

ALL_DESIGN_SECTIONS = [
    "Summary",
    "Goals and non-goals",
    "Background",
    "Proposed design",
    "Alternatives",
    "Data and API",
    "Security and privacy",
    "Failure modes",
    "Observability",
    "Rollout and rollback",
    "Testing",
    "Open questions",
]


def _design_body(headings_list: list[str]) -> str:
    """Build a design document body from a list of heading titles."""
    return "\n".join(f"## {h}" for h in headings_list)


class TestMissingSectionsDesign:
    """Test missing sections for design documents."""

    def test_all_sections_present(self) -> None:
        """A design body with every section gives []."""
        body = _design_body(ALL_DESIGN_SECTIONS)
        assert missing_sections(body, "design") == []

    def test_two_sections_missing(self) -> None:
        """Removing two sections gives them in template order."""
        removed = {"Proposed design", "Rollout and rollback"}
        headings_list = [s for s in ALL_DESIGN_SECTIONS if s not in removed]
        body = _design_body(headings_list)
        result = missing_sections(body, "design")
        assert result == ["Proposed design", "Rollout and rollback"]

    def test_proposed_design_v2_matches(self) -> None:
        """## Proposed design (v2) matches 'Proposed design'."""
        headings_list = ALL_DESIGN_SECTIONS.copy()
        headings_list[3] = "Proposed design (v2)"
        body = _design_body(headings_list)
        assert missing_sections(body, "design") == []

    def test_failure_modes_table_matches(self) -> None:
        """## Failure modes: table matches 'Failure modes'."""
        headings_list = ALL_DESIGN_SECTIONS.copy()
        headings_list[7] = "Failure modes: table"
        body = _design_body(headings_list)
        assert missing_sections(body, "design") == []

    def test_proposed_designs_no_match(self) -> None:
        """## Proposed designs does not match 'Proposed design'."""
        headings_list = ALL_DESIGN_SECTIONS.copy()
        headings_list[3] = "Proposed designs"
        body = _design_body(headings_list)
        result = missing_sections(body, "design")
        assert "Proposed design" in result

    def test_case_insensitive(self) -> None:
        """Matching is case-insensitive."""
        headings_list = ALL_DESIGN_SECTIONS.copy()
        headings_list[0] = "SUMMARY"
        body = _design_body(headings_list)
        result = missing_sections(body, "design")
        assert "Summary" not in result

    def test_unknown_type(self) -> None:
        """Unknown type 'notes' gives []."""
        assert missing_sections("## Hello", "notes") == []

    def test_section_in_code_fence_missing(self) -> None:
        """A section only inside a code fence counts as missing."""
        body = "## Summary\n```\n## Goals and non-goals\n```\n## Background"
        result = missing_sections(body, "design")
        assert "Goals and non-goals" in result

    def test_trailing_space_heading(self) -> None:
        """Heading '## Data and API ' with trailing space matches."""
        headings_list = ALL_DESIGN_SECTIONS.copy()
        headings_list[5] = "Data and API "
        body = _design_body(headings_list)
        result = missing_sections(body, "design")
        assert "Data and API" not in result

    def test_adr_all_six_sections(self) -> None:
        """ADR template with all six sections gives []."""
        body = "\n".join(
            f"## {s}"
            for s in [
                "Context",
                "Decision drivers",
                "Options considered",
                "Decision",
                "Consequences",
                "Links",
            ]
        )
        assert missing_sections(body, "adr") == []
