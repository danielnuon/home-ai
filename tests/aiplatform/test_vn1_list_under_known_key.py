"""A list may only stand under a front matter key the vault doesn't read (vn1)."""

import pytest

from aiplatform.vault.notes import NoteError, split_front_matter


@pytest.mark.parametrize("item", ["- a", "  - a", "  a"])
@pytest.mark.parametrize("key", ["status:", "status: done", "due:", "area:"])
def test_a_list_under_a_known_key_is_refused(key: str, item: str) -> None:
    """Skipping it would hide a value the Owner wrote, with or without spaces before the dash."""
    with pytest.raises(NoteError, match=r"^line 4: list or indented line under known key "):
        split_front_matter(f"---\ntags: x\n{key}\n{item}\n---\nBody")


@pytest.mark.parametrize("item", ["- a", "  - a"])
def test_a_list_under_another_key_stays_allowed(item: str) -> None:
    """Also when a known key follows, and before any key."""
    text = f"---\n{item}\ntags:\n{item}\n{item}\ntype: note\n---\nBody"
    assert split_front_matter(text) == ({"type": "note"}, "Body", 8)
