"""Tests for the missing_sections function in docs_checks."""

from aiplatform.development.docs_checks import missing_sections


class TestMissingSectionsBasic:
    """Basic tests for missing_sections."""

    def test_design_with_all_sections(self):
        """A design body with every section gives []."""
        body = "\n".join(
            [
                "## Goals",
                "## Non-Goals",
                "## Design",
                "## Alternatives",
            ]
        )
        assert missing_sections(body, "design") == []

    def test_design_missing_two_sections(self):
        """Removing two sections gives them in template order."""
        body = "\n".join(
            [
                "## Goals",
                "## Design",
            ]
        )
        assert missing_sections(body, "design") == ["Non-Goals", "Alternatives"]

    def test_unknown_doc_type(self):
        """Unknown type 'notes' gives []."""
        assert missing_sections("## Something", "notes") == []


class TestMissingSectionsMatching:
    """Tests for heading matching behavior."""

    def test_heading_with_paren_suffix(self):
        """## Proposed design (v2) matches 'Design'."""
        body = "## Proposed design (v2)"
        assert missing_sections(body, "design") == ["Goals", "Non-Goals", "Alternatives"]

    def test_heading_with_colon_suffix(self):
        """## Failure modes: table matches 'Failure modes'."""
        body = "## Failure modes: table"
        assert missing_sections(body, "adr") == ["Context", "Decision", "Consequences"]

    def test_heading_does_not_match_prefix(self):
        """## Proposed designs does not match 'Proposed design'."""
        body = "## Proposed designs"
        assert missing_sections(body, "adr") == ["Context", "Decision", "Consequences"]

    def test_case_insensitive_matching(self):
        """Matching is case-insensitive."""
        body = "## goals\n## NON-GOALS\n## design\n## ALTERNATIVES"
        assert missing_sections(body, "design") == []


class TestMissingSectionsEdgeCases:
    """Edge case tests for missing_sections."""

    def test_heading_with_trailing_space(self):
        """Heading with trailing space matches the section."""
        body = "## Goals   "
        result = missing_sections(body, "design")
        assert "Goals" not in result

    def test_section_only_in_code_fence(self):
        """A section only inside a code fence counts as missing."""
        body = "\n".join(
            [
                "## Goals",
                "```",
                "## Non-Goals",
                "```",
                "## Design",
                "## Alternatives",
            ]
        )
        assert missing_sections(body, "design") == ["Non-Goals"]

    def test_adr_with_all_sections(self):
        """ADR template with all sections gives []."""
        body = "\n".join(
            [
                "## Context",
                "## Decision",
                "## Consequences",
            ]
        )
        assert missing_sections(body, "adr") == []
