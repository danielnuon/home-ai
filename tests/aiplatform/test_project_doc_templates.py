"""Tests that every project document template passes the docs checks.

Phase 11, decision 235.
"""

from pathlib import Path

import pytest

from aiplatform.development import docs_checks

TEMPLATES_DIR = Path("templates/project/docs/templates")


def _load_template(name: str) -> str:
    """Load a template file by name."""
    return (TEMPLATES_DIR / name).read_text()


def _frontmatter(name: str) -> dict[str, str | list[str]]:
    """Return the frontmatter dict for a template file."""
    text = _load_template(name)
    result = docs_checks.split_frontmatter(text)
    assert result is not None, f"{name}: split_frontmatter returned None"
    return result[0]


def _body(name: str) -> str:
    """Return the body for a template file."""
    text = _load_template(name)
    result = docs_checks.split_frontmatter(text)
    assert result is not None, f"{name}: split_frontmatter returned None"
    return result[1]


def _type(name: str) -> str:
    """Return the type for a template file."""
    return _frontmatter(name)["type"]


def _headings(name: str) -> list[str]:
    """Return the level-2 headings for a template file."""
    return docs_checks.headings(_body(name))


TEMPLATE_FILES = sorted(f.name for f in TEMPLATES_DIR.iterdir() if f.suffix == ".md")


@pytest.mark.parametrize("name", TEMPLATE_FILES)
def test_split_frontmatter_is_not_none(name: str) -> None:
    """split_frontmatter returns a tuple for every template file."""
    text = _load_template(name)
    result = docs_checks.split_frontmatter(text)
    assert result is not None


@pytest.mark.parametrize("name", TEMPLATE_FILES)
def test_frontmatter_problems_is_empty(name: str) -> None:
    """frontmatter_problems returns [] for every template file."""
    meta = _frontmatter(name)
    problems = docs_checks.frontmatter_problems(
        meta, path=f"templates/project/docs/templates/{name}"
    )
    assert problems == []


@pytest.mark.parametrize("name", TEMPLATE_FILES)
def test_missing_sections_is_empty(name: str) -> None:
    """missing_sections returns [] for every template file."""
    body = _body(name)
    doc_type = _type(name)
    missing = docs_checks.missing_sections(body, doc_type)
    assert missing == []


@pytest.mark.parametrize("name", TEMPLATE_FILES)
def test_headings_match_template_sections(name: str) -> None:
    """Every ## heading in a template is in the template section list."""
    doc_type = _type(name)
    expected = docs_checks.TEMPLATE_SECTIONS.get(doc_type, ())
    found = _headings(name)
    assert set(found) == set(expected)


def test_adr_id_matches_adr_id_pattern() -> None:
    """The ADR template id ADR-0000 matches the ADR_ID regex."""
    meta = _frontmatter("adr.md")
    assert meta["id"] == "ADR-0000"
    assert docs_checks.ADR_ID.match(meta["id"]) is not None


def test_release_packet_type_has_hyphen() -> None:
    """The release-packet template uses type with a hyphen."""
    meta = _frontmatter("release-packet.md")
    assert meta["type"] == "release-packet"
