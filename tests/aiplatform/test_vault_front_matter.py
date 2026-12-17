"""Tests for split_front_matter (spec v2 §7.2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.vault.notes import FIELDS, NoteError, split_front_matter


def test_basic_front_matter() -> None:
    """Parses a simple front matter block with type and area."""
    text = "---\ntype: project\narea: home-yard\n---\n# Roof\nbody\n"
    fields, body, body_line = split_front_matter(text)
    assert fields == {"type": "project", "area": "home-yard"}
    assert body == "# Roof\nbody\n"
    assert body_line == 5


def test_no_front_matter() -> None:
    """Text without a leading --- returns empty fields and the original text."""
    text = "# Hi\n"
    fields, body, body_line = split_front_matter(text)
    assert fields == {}
    assert body == "# Hi\n"
    assert body_line == 1


def test_crlf_line_endings() -> None:
    r"""\r\n line endings produce the same result as \n."""
    text = "---\r\ntype: project\r\narea: home-yard\r\n---\r\n# Roof\r\nbody\r\n"
    fields, body, body_line = split_front_matter(text)
    assert fields == {"type": "project", "area": "home-yard"}
    assert body == "# Roof\nbody\n"
    assert body_line == 5


def test_list_values_under_unknown_key() -> None:
    """List items under an unknown key are skipped; known keys are parsed."""
    text = "---\ntags:\n  - a\n- b\ntype: note\n---\n"
    fields, body, body_line = split_front_matter(text)
    assert fields == {"type": "note"}
    assert body == ""
    assert body_line == 7


def test_quote_removal() -> None:
    """Matching surrounding quotes are stripped; mismatched quotes are kept."""
    text = "---\nnext_action: \"Call the roofer\"\nasset: 'honda-crv'\n---\n"
    fields, _, _ = split_front_matter(text)
    assert fields["next_action"] == "Call the roofer"
    assert fields["asset"] == "honda-crv"
    # Mismatched quotes: "a' keeps both quote characters
    text2 = "---\nnext_action: \"a'\n---\n"
    fields2, _, _ = split_front_matter(text2)
    assert fields2["next_action"] == "\"a'"


def test_empty_value_left_out() -> None:
    """A key with an empty value is not included in the result dict."""
    text = "---\ndue:\ntype: note\n---\n"
    fields, _, _ = split_front_matter(text)
    assert "due" not in fields
    assert fields == {"type": "note"}


@pytest.mark.parametrize(
    "type_value",
    ["[a]", "{a: 1}", "&x", "*x", "!!python/object x", "|", ">"],
)
def test_yaml_special_values_raise(type_value: str) -> None:
    """YAML flow collections, anchors, tags, and block indicators raise NoteError."""
    text = f"---\ntype: {type_value}\n---\n"
    with pytest.raises(NoteError):
        split_front_matter(text)


def test_repeated_known_key_raises() -> None:
    """A repeated known key raises NoteError."""
    text = "---\ntype: note\ntype: project\n---\n"
    with pytest.raises(NoteError):
        split_front_matter(text)


def test_repeated_unknown_key_does_not_raise() -> None:
    """A repeated unknown key does not raise."""
    text = "---\nfoo: a\nfoo: b\n---\n"
    fields, _, _ = split_front_matter(text)
    assert fields == {}


@pytest.mark.parametrize(
    "text",
    [
        "---\ntype: note\n",
        "---\nnot a key\n---\n",
        "---\ntype: note\n  - x\n---\n",
    ],
)
def test_malformed_front_matter_raises(text: str) -> None:
    """No closing ---, non-key line, and indented list under known key raise."""
    with pytest.raises(NoteError):
        split_front_matter(text)


def test_title_less_note_with_max_next_action() -> None:
    """A title-less note with next_action of exactly 500 chars is kept."""
    value = "x" * 500
    text = f"---\nnext_action: {value}\n---\n"
    fields, _, _ = split_front_matter(text)
    assert fields["next_action"] == value


def test_title_less_note_next_action_too_long() -> None:
    """A next_action value of 501 chars raises NoteError."""
    value = "x" * 501
    text = f"---\nnext_action: {value}\n---\n"
    with pytest.raises(NoteError):
        split_front_matter(text)


@given(st.text(max_size=300))
def test_hypothesis_front_matter_keys_in_fields(s: str) -> None:
    """Every returned key from a random front matter is in FIELDS."""
    text = f"---\n{s}\n---\nbody"
    try:
        fields, _, _ = split_front_matter(text)
    except NoteError:
        return
    for key in fields:
        assert key in FIELDS
