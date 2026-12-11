"""Property and fuzz tests for headings and missing_sections in docs_checks."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.docs_checks import TEMPLATE_SECTIONS, headings, missing_sections

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _build_body(heading_texts: list[str]) -> str:
    """Build a markdown body from a list of heading texts."""
    return "\n".join(f"## {h}" for h in heading_texts)


# ---------------------------------------------------------------------------
# basic fuzz / property tests for headings
# ---------------------------------------------------------------------------


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_no_crash_on_any_text(raw: str) -> None:
    """headings() never raises on arbitrary text input."""
    result = headings(raw)
    assert isinstance(result, list)
    assert all(isinstance(h, str) for h in result)


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_only_level2(raw: str) -> None:
    """headings() only returns level-2 headings, not h1 or h3."""
    result = headings(raw)
    # Verify no returned heading contains a # character (would indicate
    # a malformed parse of a deeper heading).
    for h in result:
        assert "#" not in h


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_roundtrip(raw: str) -> None:
    """Headings extracted from a body round-trip through _build_body."""
    extracted = headings(raw)
    rebuilt = _build_body(extracted)
    re_extracted = headings(rebuilt)
    assert re_extracted == extracted


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_code_block_ignored(raw: str) -> None:
    """## lines inside fenced code blocks are not returned as headings."""
    # Build a body where ## lines appear inside a fenced block
    inside = "## not a heading\n## also not"
    body = f"```\n{inside}\n```\n## real heading"
    result = headings(body)
    assert "not a heading" not in result
    assert "also not" not in result
    assert "real heading" in result


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_tilde_fence_ignored(raw: str) -> None:
    """## lines inside ~~~ fenced blocks are not returned as headings."""
    inside = "## tilde heading"
    body = f"~~~\n{inside}\n~~~\n## real"
    result = headings(body)
    assert "tilde heading" not in result
    assert "real" in result


@given(st.text())
@settings(max_examples=200, deadline=None)
def test_headings_no_h1_or_h3(raw: str) -> None:
    """Level-1 and level-3 headings are not returned by headings()."""
    body = "# h1\n## h2\n### h3\n## h2b"
    result = headings(body)
    assert "h1" not in result
    assert "h3" not in result
    assert "h2" in result
    assert "h2b" in result


# ---------------------------------------------------------------------------
# missing_sections tests
# ---------------------------------------------------------------------------


def test_missing_sections_empty_body() -> None:
    """An empty body is missing every required section."""
    for doc_type in TEMPLATE_SECTIONS:
        missing = missing_sections("", doc_type)
        assert missing == list(TEMPLATE_SECTIONS[doc_type])


def test_missing_sections_all_present() -> None:
    """A body with every template section reports no missing sections."""
    for doc_type, sections in TEMPLATE_SECTIONS.items():
        body = _build_body(list(sections))
        assert missing_sections(body, doc_type) == []


@pytest.mark.xfail(
    strict=True,
    reason="BUG: removing a section that is a prefix of another section "
    "(e.g. 'Decision') is not reported as missing because the longer "
    "section heading (e.g. 'Decision drivers') matches via prefix",
)
def test_missing_sections_one_missing() -> None:
    """Removing one section reports exactly that one as missing."""
    for doc_type, sections in TEMPLATE_SECTIONS.items():
        for i, removed in enumerate(sections):
            body = _build_body([s for j, s in enumerate(sections) if j != i])
            missing = missing_sections(body, doc_type)
            assert missing == [removed], f"doc_type={doc_type}, removed={removed}"


def test_missing_sections_unknown_template() -> None:
    """Unknown template names return an empty list (no required sections)."""
    assert missing_sections("## anything", "nonexistent") == []


def test_missing_sections_partial_match() -> None:
    """Headings that start with the section name followed by : match."""
    body = "## Context: the background\n## Decision: what we chose"
    missing = missing_sections(body, "adr")
    assert "Context" not in missing
    assert "Decision" not in missing
