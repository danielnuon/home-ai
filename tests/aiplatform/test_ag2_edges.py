"""Cases of ``changed_text`` and ``check_values`` that no other ag2 test proves."""

import pytest

from aiplatform.aivault.suggested_edits import EditError, changed_text, check_values

NOTE = "---\ntype: task\n---\n"


@pytest.mark.parametrize("mark", ["\u2028", "\u2029", "\u200b", "\u202e"])
def test_hidden_marks(mark: str) -> None:
    """A mark inside a value is refused by both functions, wherever the value goes."""
    for values in ({"next_action": f"Call{mark}back"}, {"add": f"Call{mark}back"}):
        with pytest.raises(EditError, match=r"^That isn't a change Atlas can suggest\.$"):
            check_values("note.edit", values, ())
    for front, add in (({"next_action": f"Call{mark}back"}, ""), ({}, f"Call{mark}back")):
        with pytest.raises(EditError, match=r"^That note can't be changed here\.$"):
            changed_text(NOTE, front, add)


@pytest.mark.parametrize(
    ("text", "front", "add"),
    [
        (NOTE, {"due": ""}, ""),  # A blank value would only be left out.
        (NOTE, {"next_action": "two\nlines"}, ""),
        (NOTE, {"tags": "x"}, ""),
        (NOTE, {}, "one\n---\ntwo"),
        ("---\ndue:\ndue: 2026-01-02\n---\n", {"due": "2026-01-03"}, ""),
        ("---\ndue: 2026-01-02\ndue:\n---\n", {"due": "2026-01-03"}, ""),
    ],
)
def test_refused(text: str, front: dict[str, str], add: str) -> None:
    """Nothing is written that doesn't read back as what was asked."""
    with pytest.raises(EditError, match=r"^That note can't be changed here\.$"):
        changed_text(text, front, add)


@pytest.mark.parametrize(
    ("text", "front", "add", "result"),
    [
        (NOTE, {}, "More.", NOTE + "\nMore.\n"),
        ("---\ntype: task\n---", {}, "More.", NOTE + "\nMore.\n"),
        (
            "---\ntype: task\n---",
            {"due": "2026-01-02"},
            "",
            "---\ntype: task\ndue: 2026-01-02\n---",
        ),
        ("", {}, "More.", "More.\n"),
        ("Words", {}, "More.", "Words\n\nMore.\n"),
        ("Words\n\n\n", {}, "More.", "Words\n\n\nMore.\n"),
    ],
)
def test_exact_result(text: str, front: dict[str, str], add: str, result: str) -> None:
    """Notes without a body or a last line end, to the byte."""
    assert changed_text(text, front, add) == result
