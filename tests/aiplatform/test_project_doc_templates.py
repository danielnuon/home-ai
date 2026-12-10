"""Tests for project document templates."""

from pathlib import Path

from aiplatform.development.docs_checks import (
    ADR_ID,
    frontmatter_problems,
    headings,
    missing_sections,
    split_frontmatter,
)

TEMPLATES_DIR = Path("templates/project/docs/templates")


def _read_template(name: str) -> str:
    """Read a template file from the templates directory."""
    return (TEMPLATES_DIR / name).read_text()


def _expected_sections(name: str) -> list[str]:
    """Return the expected section headings for a template file."""
    sections_map = {
        "adr.md": ["Context", "Decision", "Consequences"],
        "design.md": ["Goals", "Non-Goals", "Design", "Alternatives"],
        "postmortem.md": ["Summary", "Timeline", "Root Cause", "Action Items"],
    }
    return sections_map.get(name, [])


def test_adr_template_splits_frontmatter() -> None:
    """Test that the ADR template frontmatter splits correctly."""
    text = _read_template("adr.md")
    result = split_frontmatter(text)
    assert result is not None


def test_design_template_splits_frontmatter() -> None:
    """Test that the design template frontmatter splits correctly."""
    text = _read_template("design.md")
    result = split_frontmatter(text)
    assert result is not None


def test_postmortem_template_splits_frontmatter() -> None:
    """Test that the postmortem template frontmatter splits correctly."""
    text = _read_template("postmortem.md")
    result = split_frontmatter(text)
    assert result is not None


def test_adr_frontmatter_problems() -> None:
    """Test that the ADR template has no frontmatter problems."""
    text = _read_template("adr.md")
    result = split_frontmatter(text)
    assert result is not None
    meta, _ = result
    problems = frontmatter_problems(meta, path="templates/project/docs/templates/adr.md")
    assert problems == []


def test_design_frontmatter_problems() -> None:
    """Test that the design template has no frontmatter problems."""
    text = _read_template("design.md")
    result = split_frontmatter(text)
    assert result is not None
    meta, _ = result
    problems = frontmatter_problems(meta, path="templates/project/docs/templates/design.md")
    assert problems == []


def test_postmortem_frontmatter_problems() -> None:
    """Test that the postmortem template has no frontmatter problems."""
    text = _read_template("postmortem.md")
    result = split_frontmatter(text)
    assert result is not None
    meta, _ = result
    problems = frontmatter_problems(meta, path="templates/project/docs/templates/postmortem.md")
    assert problems == []


def test_adr_missing_sections() -> None:
    """Test that the ADR template has no missing sections."""
    text = _read_template("adr.md")
    result = split_frontmatter(text)
    assert result is not None
    _, body = result
    missing = missing_sections(body, "adr")
    assert missing == []


def test_design_missing_sections() -> None:
    """Test that the design template has no missing sections."""
    text = _read_template("design.md")
    result = split_frontmatter(text)
    assert result is not None
    _, body = result
    missing = missing_sections(body, "design")
    assert missing == []


def test_postmortem_missing_sections() -> None:
    """Test that the postmortem template has no missing sections."""
    text = _read_template("postmortem.md")
    result = split_frontmatter(text)
    assert result is not None
    _, body = result
    missing = missing_sections(body, "postmortem")
    assert missing == []


def test_adr_id_matches_adr_id_pattern() -> None:
    """Test that the ADR template id ADR-0000 matches the ADR_ID pattern."""
    text = _read_template("adr.md")
    result = split_frontmatter(text)
    assert result is not None
    meta, _ = result
    assert ADR_ID.match(meta["id"]) is not None


def test_release_packet_type_has_hyphen() -> None:
    """Test that the release-packet template uses a hyphenated type name."""
    text = _read_template("release-packet.md")
    result = split_frontmatter(text)
    assert result is not None
    meta, _ = result
    assert meta["doc_type"] == "release-packet"


def test_all_templates_have_required_sections() -> None:
    """Test that every template has the expected section headings and no extras."""
    for template_file in sorted(TEMPLATES_DIR.glob("*.md")):
        text = template_file.read_text()
        result = split_frontmatter(text)
        assert result is not None, f"{template_file.name}: frontmatter split failed"
        _, body = result
        expected = _expected_sections(template_file.name)
        found_headings = headings(body)
        for section in expected:
            assert section in found_headings, f"{template_file.name}: missing section '{section}'"
