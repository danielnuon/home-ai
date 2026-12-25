r"""Filing a capture (fc1a): the exact new text, and every refusal with its fixed sentence."""

import pytest

from aiplatform.aivault.filing import FilingError, filed_text
from aiplatform.vault import notes

UNREADABLE = "The note's front matter can't be read. Fix it in your editor first."
BAD_DATE = "The due date must be a real date."
CAPTURE = (
    "---\ntype: note\narea: home-yard\nupdated: 2026-01-02T03:04\n---\n\n# Gutter\n\nIt leaks.\n"
)
BODY = "updated: 2026-01-02T03:04\n---\n\n# Gutter\n\nIt leaks.\n"


def _refusal(text: str, kind: str = "task", due: str = "") -> str:
    """The sentence a filing is refused with; nothing of the note is behind it."""
    with pytest.raises(FilingError) as caught:
        filed_text(text, kind, "home-yard", due)
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    assert "secret-sentinel" not in str(caught.value)
    return str(caught.value)


@pytest.mark.parametrize(
    ("kind", "due", "head"),
    [
        ("task", "2026-02-01", "type: task\narea: career\nstatus: active\ndue: 2026-02-01\n"),
        ("project", "", "type: project\narea: career\nstatus: active\n"),
        ("note", "", "type: note\narea: career\n"),
    ],
)
def test_a_capture_is_filed(kind: str, due: str, head: str) -> None:
    """The four keys are set first; the other lines and the body stay."""
    assert filed_text(CAPTURE, kind, "career", due) == "---\n" + head + BODY


def test_other_lines_stay_in_order() -> None:
    """Lists, comments and unknown keys stay; an old status and due date go."""
    text = (
        "---  \ntags:\n  - one\n  - two\nstatus: done\n# mine\naliases: x\n"
        "due: 2020-01-01\nstatus-note: y\n---\nBody\n"
    )
    assert filed_text(text, "task", "career", "") == (
        "---\ntype: task\narea: career\nstatus: active\n"
        "tags:\n  - one\n  - two\n# mine\naliases: x\nstatus-note: y\n---\nBody\n"
    )


@pytest.mark.parametrize("text", ["# Gutter\n\nIt leaks.", "One\n---\nTwo\n---\n", ""])
def test_text_without_front_matter(text: str) -> None:
    """A new block, a blank line and the whole text."""
    assert filed_text(text, "note", "career", "") == (
        "---\ntype: note\narea: career\n---\n\n" + text
    )


@pytest.mark.parametrize("text", [CAPTURE, "Just text\nTwo lines\n"])
def test_windows_line_ends(text: str) -> None:
    r"""``\r\n`` everywhere gives the same result as ``\n``."""
    windows = text.replace("\n", "\r\n")
    assert filed_text(windows, "task", "career", "") == filed_text(text, "task", "career", "")


def test_unknown_kind() -> None:
    """Only the three kinds can be filed."""
    assert _refusal(CAPTURE, "idea") == "Pick note, task or project."


def test_note_with_a_due_date() -> None:
    """A note has no due date, whatever the date is."""
    assert _refusal(CAPTURE, "note", "2026-02-01") == "A note has no due date; make it a task."


@pytest.mark.parametrize(
    "due",
    [
        "2026-02-30",
        "2026-2-1",
        "20260201",
        "2026-W05-7",
        "tomorrow",
        "2026-02-01\n",
        " ",
        "２０２６-02-01",
    ],
)
def test_not_a_real_date(due: str) -> None:
    """One form of a date, and only days that exist."""
    assert _refusal(CAPTURE, "task", due) == BAD_DATE


@pytest.mark.parametrize(
    "text",
    [
        "---\ntype: note\nsecret-sentinel",
        "---\ntags:\narea: x\n  - secret-sentinel\n---\n",
        "---\ntags:\n- a\nstatus:\n- secret-sentinel\n---\n",
        "---\ntags:\n- a\nstatus:\n\n# c\n- secret-sentinel\n---\n",
        "---\nsecret-sentinel\n---\n",
        "---\ntype: note\nupdated: secret-sentinel\n---\n",
        "secret-sentinel \ud800",
        "---\ntype: note\n---\nsecret-sentinel \ud800",
    ],
)
def test_a_note_that_cannot_be_read(text: str) -> None:
    """A list never moves to another key, and no error shows the note."""
    assert _refusal(text) == UNREADABLE


@pytest.mark.parametrize("area", ["career\npriority: 1\narea: x", "'career'", " career", ""])
def test_an_area_that_is_no_plain_value(area: str) -> None:
    """The result is read back, so an area must mean exactly itself."""
    with pytest.raises(FilingError, match="can't be read"):
        filed_text(CAPTURE, "task", area, "")


def test_the_size_limit_counts_the_result() -> None:
    """A result of exactly the limit is fine; one byte more is refused."""
    room = notes.MAX_NOTE_BYTES - len(filed_text("é", "task", "home-yard", "").encode())
    fits = "é" + "x" * room
    assert len(filed_text(fits, "task", "home-yard", "").encode()) == notes.MAX_NOTE_BYTES
    assert _refusal(fits + "x") == UNREADABLE
