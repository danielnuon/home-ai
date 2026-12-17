"""Tests for slug and front_matter in aiplatform.vault.migrate."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.vault.migrate import front_matter, slug
from aiplatform.vault.notes import NoteError, split_front_matter


def test_slug_basic() -> None:
    """slug("Fix the Roof!", "C-12") is "fix-the-roof-c-12"."""
    assert slug("Fix the Roof!", "C-12") == "fix-the-roof-c-12"


def test_slug_non_ascii_punctuation() -> None:
    """Non-ASCII and punctuation become separators; runs collapse."""
    assert slug("Café — bills", "x1") == "caf-bills-x1"


def test_slug_long_title_cut() -> None:
    """A 200-char title is cut to 60; no -- or trailing - before id."""
    long_title = "A" * 200
    result = slug(long_title, "B")
    assert len(result) == 62
    assert "--" not in result
    assert not result.endswith("-")


def test_slug_empty_inputs() -> None:
    """slug("", "A") is "a"; slug("!!!", "") is "x"."""
    assert slug("", "A") == "a"
    assert slug("!!!", "") == "x"
    for _ in range(10):
        r = slug("!!!", "")
        assert not r.startswith(".")
        assert not r.startswith("-")


def test_front_matter_basic() -> None:
    """front_matter with type, lead_days, and None due."""
    expected = "---\ntype: task\nlead_days: 7\n---\n"
    assert front_matter({"type": "task", "lead_days": 7, "due": None}) == expected


def test_front_matter_quoting() -> None:
    """Values starting with special chars or containing ": " or " #" are quoted."""
    special_starts = ["[", "{", "&", "*", "!", "|", ">", '"', "'"]
    for ch in special_starts:
        val = ch + "value"
        result = front_matter({"key": val})
        assert f'key: "{val}"' in result, f"Failed for {ch!r}"
    assert front_matter({"key": "has: colon"}) == '---\nkey: "has: colon"\n---\n'
    assert front_matter({"key": "has # hash"}) == '---\nkey: "has # hash"\n---\n'


def test_front_matter_newlines_and_empty() -> None:
    """Newlines in a value become spaces; empty strings are left out."""
    result = front_matter({"key": "hello\nworld"})
    assert "key: hello world" in result
    result2 = front_matter({"key": ""})
    assert "key:" not in result2


@given(
    values=st.dictionaries(
        st.sampled_from(["type", "area", "next_action", "repeat"]),
        st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=80),
    )
)
@settings(max_examples=200, deadline=None)
def test_front_matter_round_trip(values: dict) -> None:
    """Round trip: split_front_matter(front_matter(values) + "body") returns cleaned values."""
    fm = front_matter(values)
    text = fm + "body"
    cleaned: dict[str, str] = {}
    for k, v in values.items():
        if v is None:
            continue
        s = str(v).replace("\n", " ").replace("\r", " ").strip()
        if not s:
            continue
        if len(s) > 500:
            try:
                split_front_matter(text)
                raise AssertionError("Expected NoteError")
            except NoteError:
                return
        cleaned[k] = s
    try:
        result, _body, _ = split_front_matter(text)
        assert result == cleaned
    except NoteError:
        for v in values.values():
            s = str(v).replace("\n", " ").replace("\r", " ").strip()
            if len(s) > 500:
                return
        raise


def test_slug_cut_ending_on_separator() -> None:
    """A cut that lands on a separator drops it, so no ``--`` appears before the id."""
    title = "a" * 59 + " tail"
    assert slug(title, "B") == "a" * 59 + "-b"


def test_slug_text_with_empty_id_part() -> None:
    """An id with no usable characters becomes ``x`` after the text part."""
    assert slug("Roof", "!!!") == "roof-x"
