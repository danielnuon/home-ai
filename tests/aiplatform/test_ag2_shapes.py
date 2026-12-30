"""Tests for check_values in suggested_edits: valid inputs return unchanged dict, invalid inputs raise EditError."""

import pytest

from aiplatform.aivault.suggested_edits import EditError, check_values

BAD_VALUE = "XYZzy_bad_value_42"

AREAS = ["dev", "captures", "finances"]


# --- Valid cases: must return the exact dict contents unchanged ---


def test_task_create_minimal() -> None:
    """A task create with just type, title and area returns the same dict."""
    values = {"type": "task", "title": "Build test", "area": "dev"}
    expected = values.copy()
    assert check_values("note.create", values, AREAS) == expected
    assert values == expected


def test_note_create_with_text() -> None:
    """A note create with type, title, area and text returns the same dict."""
    values = {"type": "note", "title": "Read spec", "area": "dev", "text": "Some text here."}
    expected = values.copy()
    assert check_values("note.create", values, AREAS) == expected
    assert values == expected


def test_task_filing_with_due() -> None:
    """A task filing with type, area and due returns the same dict."""
    values = {"type": "task", "area": "captures", "due": "2026-12-01"}
    expected = values.copy()
    assert check_values("note.file", values, AREAS) == expected
    assert values == expected


def test_task_filing_without_due() -> None:
    """A task filing with just type and area returns the same dict."""
    values = {"type": "task", "area": "captures"}
    expected = values.copy()
    assert check_values("note.file", values, AREAS) == expected
    assert values == expected


def test_due_only_edit() -> None:
    """A note.edit with only due returns the same dict."""
    values = {"due": "2026-12-01"}
    expected = values.copy()
    assert check_values("note.edit", values, AREAS) == expected
    assert values == expected


def test_waiting_status_edit() -> None:
    """A note.edit with only status=waiting returns the same dict."""
    values = {"status": "waiting"}
    expected = values.copy()
    assert check_values("note.edit", values, AREAS) == expected
    assert values == expected


def test_add_only_edit() -> None:
    """A note.edit with only add returns the same dict."""
    values = {"add": "New line of text."}
    expected = values.copy()
    assert check_values("note.edit", values, AREAS) == expected
    assert values == expected


def test_note_done_empty_values() -> None:
    """note.done with an empty dict returns the same empty dict."""
    values: dict[str, str] = {}
    expected = values.copy()
    assert check_values("note.done", values, AREAS) == expected
    assert values == expected


# --- Invalid cases: must raise EditError with the exact message ---


def test_unknown_kind() -> None:
    """An unknown kind raises EditError with the fixed message."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("unknown.kind", {"type": "task"}, AREAS)


def test_non_dict_values() -> None:
    """A non-dict values argument raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", "not a dict", AREAS)


def test_non_string_key() -> None:
    """A non-string key in values raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", {1: BAD_VALUE}, AREAS)


def test_non_string_value() -> None:
    """A non-string value in values raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", {"type": 42}, AREAS)


def test_extra_key() -> None:
    """An extra key not in VALUES raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values(
            "note.create", {"type": "task", "title": "T", "area": "dev", "extra": BAD_VALUE}, AREAS
        )


def test_missing_required_key() -> None:
    """Missing a required key raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", {"type": "task", "title": "T"}, AREAS)


def test_empty_edit() -> None:
    """note.edit with an empty dict raises EditError (needs at least one value)."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.edit", {}, AREAS)


def test_unknown_area() -> None:
    """An area not in the areas collection raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", {"type": "task", "title": "T", "area": "unknown"}, [])


def test_done_status() -> None:
    """status=done raises EditError (done has its own kind)."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.edit", {"status": "done"}, AREAS)


def test_dropped_status() -> None:
    """status=dropped raises EditError (Atlas never suggests dropped)."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.edit", {"status": "dropped"}, AREAS)


def test_blank_value() -> None:
    """A blank value raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values(
            "note.create", {"type": "task", "title": "T", "area": "dev", "text": ""}, AREAS
        )


def test_padded_value() -> None:
    """A value that differs from itself stripped raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values("note.create", {"type": "task", "title": " T ", "area": "dev"}, AREAS)


def test_note_type_with_due() -> None:
    """A note type with due raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values(
            "note.create", {"type": "note", "title": "T", "area": "dev", "due": "2026-12-01"}, AREAS
        )


def test_note_type_with_next_action() -> None:
    """A note type with next_action raises EditError."""
    with pytest.raises(EditError, match=r"That isn't a change Atlas can suggest."):
        check_values(
            "note.create",
            {"type": "note", "title": "T", "area": "dev", "next_action": "Do something"},
            AREAS,
        )
