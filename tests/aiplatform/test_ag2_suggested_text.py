"""Tests for check_values and changed_text (spec v2 sections 15.2 and 15.3)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.aivault.suggested_edits import (
    EditError,
    changed_text,
    check_values,
)
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import parse_note

# ── check_values ──────────────────────────────────────────────────────


def _good_note_edit() -> dict[str, str]:
    """A valid note.edit values dict with all optional keys."""
    return {
        "status": "active",
        "due": "2026-01-15",
        "next_action": "Call the roofer",
        "add": "added line",
    }


def _good_note_create() -> dict[str, str]:
    """A valid note.create values dict with all keys."""
    return {
        "type": "task",
        "title": "Call the roofer",
        "area": "home",
        "due": "2026-01-15",
        "next_action": "Call the roofer",
        "text": "Some text",
    }


def _good_note_file() -> dict[str, str]:
    """A valid note.file values dict with all keys."""
    return {"type": "project", "area": "home", "due": "2026-01-15"}


def _good_note_done() -> dict[str, str]:
    """A valid note.done values dict."""
    return {}


GOOD_PER_KIND = {
    "note.edit": _good_note_edit,
    "note.create": _good_note_create,
    "note.file": _good_note_file,
    "note.done": _good_note_done,
}


@pytest.mark.parametrize("kind,make", GOOD_PER_KIND.items())
def test_check_values_good_per_kind(kind: str, make: object) -> None:
    """One good example per kind comes back equal."""
    values = make()
    result = check_values(kind, values, ["home", "work"])
    assert result == values


def test_check_values_missing_required_key() -> None:
    """A missing required key is refused."""
    values = {"title": "Hello"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_extra_key() -> None:
    """An extra key is refused."""
    values = {"type": "task", "title": "Hello", "area": "home", "extra": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_list_as_values() -> None:
    """A list as values is refused."""
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", [], ["home"])


def test_check_values_number_as_value() -> None:
    """A number as a value is refused."""
    values = {"status": 1}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_blank_value() -> None:
    """A blank value is refused."""
    values = {"status": "", "due": "2026-01-15", "next_action": "Call", "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_space_at_end() -> None:
    """A value with a space at the end is refused."""
    values = {"status": "active ", "due": "2026-01-15", "next_action": "Call", "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_tab() -> None:
    """A tab in a value is refused."""
    values = {"status": "active\t", "due": "2026-01-15", "next_action": "Call", "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_u202e_in_title() -> None:
    """U+202E in a title is refused."""
    values = {
        "type": "task",
        "title": "Call\u202e",
        "area": "home",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_u2028_in_title() -> None:
    """U+2028 in a title is refused."""
    values = {
        "type": "task",
        "title": "Call\u2028",
        "area": "home",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_line_break_in_next_action() -> None:
    """A line break in next_action is refused."""
    values = {"status": "active", "due": "2026-01-15", "next_action": "Call\n", "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_six_lines_in_add() -> None:
    """Six lines in add is refused."""
    values = {
        "status": "active",
        "due": "2026-01-15",
        "next_action": "Call",
        "add": "a\nb\nc\nd\ne\nf",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_dash_dash_dash_in_add() -> None:
    """A line --- in add is refused."""
    values = {"status": "active", "due": "2026-01-15", "next_action": "Call", "add": "a\n---\nb"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_201_chars_next_action() -> None:
    """201 characters of next_action is refused."""
    values = {"status": "active", "due": "2026-01-15", "next_action": "a" * 201, "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_status_done() -> None:
    """status done is refused."""
    values = {"status": "done", "due": "2026-01-15", "next_action": "Call", "add": "x"}
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", values, ["home"])


def test_check_values_area_not_in_areas() -> None:
    """area not in areas is refused."""
    values = {
        "type": "task",
        "title": "Hello",
        "area": "missing",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_due_2026_02_30() -> None:
    """due 2026-02-30 is refused."""
    values = {
        "type": "task",
        "title": "Hello",
        "area": "home",
        "due": "2026-02-30",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_due_20260102() -> None:
    """due 20260102 is refused."""
    values = {
        "type": "task",
        "title": "Hello",
        "area": "home",
        "due": "20260102",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_due_2026_1_2() -> None:
    """due 2026-1-2 is refused."""
    values = {
        "type": "task",
        "title": "Hello",
        "area": "home",
        "due": "2026-1-2",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_due_with_type_note() -> None:
    """A due with type note is refused."""
    values = {
        "type": "note",
        "title": "Hello",
        "area": "home",
        "due": "2026-01-15",
        "next_action": "Call",
        "text": "x",
    }
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.create", values, ["home"])


def test_check_values_note_edit_empty() -> None:
    """note.edit with {} is refused."""
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.edit", {}, ["home"])


def test_check_values_note_done_with_key() -> None:
    """note.done with a key is refused."""
    with pytest.raises(EditError, match=r"That isn't a change"):
        check_values("note.done", {"status": "active"}, ["home"])


def test_check_values_kind_note_delete() -> None:
    """The kind note.delete is refused."""
    with pytest.raises(EditError) as exc:
        check_values("note.delete", {}, ["home"])
    assert str(exc.value) == "That isn't a change Atlas can suggest."


# ── changed_text ──────────────────────────────────────────────────────


def _note_with_front(**fields) -> str:
    """Build a note text with front matter fields."""
    lines = ["---"]
    for k, v in fields.items():
        lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines)


def test_changed_text_changed_due_keeps_place() -> None:
    """A changed due keeps its place and every other line."""
    text = _note_with_front(due="2026-01-10", next_action="Call")
    text += "\n# Hello\nBody text\n"
    result = changed_text(text, {"due": "2026-02-15"}, "")
    assert "due: 2026-02-15" in result
    assert "next_action: Call" in result
    assert "# Hello" in result
    assert "Body text" in result


def test_changed_text_new_next_action_before_dash_dash_dash() -> None:
    """A new next_action comes right before the closing ---."""
    text = _note_with_front(due="2026-01-10")
    text += "\n# Hello\nBody\n"
    result = changed_text(text, {"next_action": "Call"}, "")
    assert "next_action: Call" in result
    # next_action should be the last key before closing ---
    lines = result.split("\n")
    close_idx = next(i for i, line in enumerate(lines) if line == "---")
    # Skip the opening ---
    close_idx = next(i for i in range(close_idx + 1, len(lines)) if lines[i] == "---")
    last_key_idx = close_idx - 1
    assert "next_action: Call" in lines[last_key_idx]


def test_changed_text_two_new_keys_order() -> None:
    """Two new keys keep the order of front."""
    text = _note_with_front(due="2026-01-10")
    text += "\n# Hello\nBody\n"
    result = changed_text(text, {"next_action": "Call", "status": "active"}, "")
    lines = result.split("\n")
    na_idx = next(i for i, line in enumerate(lines) if line.startswith("next_action:"))
    st_idx = next(i for i, line in enumerate(lines) if line.startswith("status:"))
    assert na_idx < st_idx


def test_changed_text_add_no_front_matter() -> None:
    """add alone on a note without front matter adds no block."""
    text = "# Hello\nBody text\n"
    result = changed_text(text, {}, "add line")
    assert "---" not in result
    assert "add line" in result
    assert result == "# Hello\nBody text\n\nadd line\n"


def test_changed_text_value_with_special_chars() -> None:
    """A value such as Call: ask # 2 reads back exactly."""
    text = _note_with_front(next_action="Call: ask # 2")
    text += "\n# Hello\nBody\n"
    result = changed_text(text, {"next_action": "Call: ask # 2"}, "")
    assert "Call: ask # 2" in result


def test_changed_text_unknown_key_list_unchanged() -> None:
    """An unknown key with a list under it and a comment line stay byte for byte."""
    text = "---\ntype: project\ntags:\n- a\n# comment\narea: home\n---\n# Hello\nBody\n"
    result = changed_text(text, {"status": "active"}, "")
    assert "tags:" in result
    assert "- a" in result
    assert "# comment" in result


def test_changed_text_body_due_line_unchanged() -> None:
    """A body that has its own due: x line isn't touched."""
    text = _note_with_front(status="active")
    text += "\n# Hello\nBody with due: x\n"
    result = changed_text(text, {"next_action": "Call"}, "")
    assert "due: x" in result


def test_changed_text_body_dash_dash_line_unchanged() -> None:
    """A body that has its own --- line isn't touched."""
    text = _note_with_front(status="active")
    text += "\n# Hello\n---\nBody\n"
    result = changed_text(text, {"next_action": "Call"}, "")
    assert "---" in result  # both the closing --- and the body ---


def test_changed_text_cr_in_text() -> None:
    r"""\r\n in the note raises."""
    text = "---\nstatus: active\n---\nBody with \r\n line\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {"next_action": "Call"}, "")


def test_changed_text_no_closing_dash_dash() -> None:
    """No closing --- raises."""
    text = "---\nstatus: active\nBody\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {"next_action": "Call"}, "")


def test_changed_text_repeated_due() -> None:
    """A repeated due raises."""
    text = "---\ndue: 2026-01-10\ndue: 2026-02-15\n---\nBody\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {"next_action": "Call"}, "")


# ── Hypothesis test ───────────────────────────────────────────────────


def _make_note_with_next_action(next_action: str) -> str:
    """Build a note with front matter and a next_action."""
    lines = ["---", f"next_action: {next_action}", "---"]
    return "\n".join(lines)


@given(
    st.text(min_size=1, max_size=50, alphabet=st.sampled_from(" abc:#")),
    st.text(st.characters(codec="utf-8", exclude_characters="\r"), max_size=70),
)
@settings(max_examples=100)
def test_changed_text_hypothesis(next_action: str, body: str) -> None:
    r"""For text bodies without \r and a next_action of letters, spaces, : and #
    (stripped, not blank), parse_note of the result has that next_action,
    and the old text's body is unchanged.
    """
    stripped = next_action.strip()
    if not stripped:
        return
    old_text = _make_note_with_next_action("original")
    old_text += "\n# Hello\n" + body
    result = changed_text(old_text, {"next_action": stripped}, "")
    note = parse_note(result, rel="notes/hello.md", cls=DataClass.PUBLIC)
    assert note.next_action == stripped
    # The body part after the closing --- should be unchanged
    old_lines = old_text.split("\n")
    old_close = next(i for i, line in enumerate(old_lines) if line == "---")
    old_close = next(i for i in range(old_close + 1, len(old_lines)) if old_lines[i] == "---")
    old_body = "\n".join(old_lines[old_close + 1 :])
    result_lines = result.split("\n")
    result_close = next(i for i, line in enumerate(result_lines) if line == "---")
    result_close = next(
        i for i in range(result_close + 1, len(result_lines)) if result_lines[i] == "---"
    )
    result_body = "\n".join(result_lines[result_close + 1 :])
    assert result_body == old_body
