"""Tests for aiplatform.vault.memory_export.memory_note."""

import pytest

from aiplatform.vault.memory_export import MemoryExportError, memory_note


def _example_item() -> dict:
    """Return the example memory item from the spec."""
    return {
        "id": "m1",
        "scope": "owner",
        "domain": "home",
        "kind": "fact",
        "text": "The gate code is on the fridge",
        "status": "active",
        "created": "2026-12-01T10:00:00Z",
        "updated": "2026-12-02T11:30:00Z",
    }


def test_example_item_rel_and_text() -> None:
    """The example item gives the expected rel and exact text."""
    item = _example_item()
    rel, text = memory_note(item)
    assert rel == "notes/memory/the-gate-code-is-on-the-fridge-m1.md"
    expected_text = (
        "---\n"
        "type: note\n"
        "area: home-yard\n"
        "updated: 2026-12-02T11:30\n"
        "---\n"
        "\n"
        "# The gate code is on the fridge\n"
        "\n"
        "The gate code is on the fridge\n"
        "\n"
        "Fact · saved 2026-12-01 · memory m1\n"
    )
    assert text == expected_text


def test_domain_none_no_area_line() -> None:
    """Domain None -> no area: line."""
    item = _example_item()
    item["domain"] = None
    _rel, text = memory_note(item)
    assert "area:" not in text


def test_100_char_text_title_first_60() -> None:
    """A 100-character text gives a title of the first 60 characters (stripped)."""
    item = _example_item()
    item["text"] = "A" * 100
    _rel, text = memory_note(item)
    # Title should be first 60 chars
    assert "# " + "A" * 60 in text


def test_text_with_newline_gives_one_line_title() -> None:
    """A text with a newline gives a one-line title."""
    item = _example_item()
    item["text"] = "Line one\nLine two"
    _rel, text = memory_note(item)
    # Title should have newline replaced with space
    assert "# Line one Line two" in text


def test_restricted_domain_raises() -> None:
    """Domain "health" (restricted) raises MemoryExportError."""
    item = _example_item()
    item["domain"] = "health"
    with pytest.raises(MemoryExportError):
        memory_note(item)


def test_missing_created_raises() -> None:
    """Missing created raises MemoryExportError."""
    item = _example_item()
    del item["created"]
    with pytest.raises(MemoryExportError):
        memory_note(item)


def test_text_not_string_raises() -> None:
    """Text not a string raises MemoryExportError."""
    item = _example_item()
    item["text"] = 123
    with pytest.raises(MemoryExportError):
        memory_note(item)


def test_kind_avoid_and_unknown_kind() -> None:
    """Kind "avoid" -> "Avoid · saved"; an unknown kind "other" -> "other · saved"."""
    item = _example_item()
    item["kind"] = "avoid"
    _rel, text = memory_note(item)
    assert "Avoid · saved" in text

    item["kind"] = "other"
    _rel, text = memory_note(item)
    assert "other · saved" in text
