"""Tests for changed_text in aiplatform.aivault.suggested_edits (spec v2 §15.2–15.3)."""

import pytest

from aiplatform.aivault.suggested_edits import EditError, changed_text
from aiplatform.vault.notes import MAX_NOTE_BYTES


def _fm_block(values: dict[str, str]) -> str:
    """Build a front-matter block: ``---``, keys, ``---``, newline."""
    lines = ["---"]
    for key, val in values.items():
        lines.append(f"{key}: {val}")
    lines.append("---")
    return "\n".join(lines) + "\n"


# ── Adding one paragraph to a nonempty body ──────────────────────────────


def test_add_to_body_ending_zero_newlines() -> None:
    """Body ending with no newline gets blank line before add, one after."""
    text = _fm_block({"type": "task"}) + "Some body text"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    # blank line before add, exactly one newline after
    assert result.endswith("text\n\nAdded paragraph\n")


def test_add_to_body_ending_one_newline() -> None:
    """Body ending with one newline gets blank line before add, one after."""
    text = _fm_block({"type": "task"}) + "Some body text\n"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    assert result.endswith("text\n\nAdded paragraph\n")


def test_add_to_body_ending_two_newlines() -> None:
    """Body ending with two newlines gets blank line before add, one after."""
    text = _fm_block({"type": "task"}) + "Some body text\n\n"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    assert result.endswith("text\n\nAdded paragraph\n")


def test_add_to_body_ending_three_newlines() -> None:
    """Body ending with three newlines gets blank line before add, one after."""
    text = _fm_block({"type": "task"}) + "Some body text\n\n\n"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    assert result == text + "Added paragraph\n"


# ── Preserve existing newline characters ─────────────────────────────────


def test_preserve_existing_newlines() -> None:
    """Every body line before add stays exactly as it was."""
    text = _fm_block({"type": "task"}) + "line one\nline two\nline three\n"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    # The body lines must appear exactly
    assert "line one\nline two\nline three\n" in result


# ── At least two newlines precede add, exactly one after ─────────────────


def test_at_least_two_before_one_after() -> None:
    """At least two newlines before add, exactly one after."""
    text = _fm_block({"type": "task"}) + "body text\n"
    add = "Added paragraph"
    result = changed_text(text, {}, add)
    # The add line must be preceded by at least two newlines
    # and followed by exactly one
    add_idx = result.index("Added paragraph")
    # Check after the add text
    after = result[add_idx + len("Added paragraph") :]
    assert after == "\n"
    # Check before the add text
    before = result[:add_idx]
    assert before.endswith("\n\n")


# ── Valid front block ────────────────────────────────────────────────────


def test_valid_front_block_replaces_key() -> None:
    """A key that is there has its line replaced in place."""
    text = _fm_block({"type": "task", "status": "active"}) + "body\n"
    result = changed_text(text, {"status": "waiting"}, "")
    assert "status: waiting" in result
    assert "status: active" not in result


def test_valid_front_block_adds_new_key() -> None:
    """A new key goes right before the closing ``---``."""
    text = _fm_block({"type": "task"}) + "body\n"
    result = changed_text(text, {"area": "home"}, "")
    assert "area: home" in result
    # area line must be before the closing ---
    area_idx = result.index("area: home")
    close_idx = result.rindex("---")
    assert area_idx < close_idx


# ── No front block ───────────────────────────────────────────────────────


def test_no_front_block_gets_one() -> None:
    """A note without front matter gets a block from migrate.front_matter."""
    text = "Some body text\n"
    result = changed_text(text, {"type": "task"}, "")
    assert result.startswith("---\n")
    assert "type: task" in result
    # Check there is one blank line between the new closing --- and the body
    close_idx = result.rindex("---")
    assert result[close_idx + 3 :].startswith("\n\nSome body text\n")


# ── Empty body without a block ───────────────────────────────────────────


def test_empty_body_without_block() -> None:
    """Empty body without a block gets a block and add."""
    text = ""
    add = "Added paragraph"
    result = changed_text(text, "", add)
    assert result == "Added paragraph\n"


# ── No change for empty front and empty add ─────────────────────────────


def test_no_change_empty_front_empty_add() -> None:
    """No change for an ordinary note with empty front and empty add."""
    text = _fm_block({"type": "task"}) + "body text\n"
    result = changed_text(text, {}, "")
    assert result == text


# ── EditError: carriage return ───────────────────────────────────────────


def test_edit_error_cr() -> None:
    """CR in the note raises EditError with exact message."""
    text = _fm_block({"type": "task"}) + "body\r\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {}, "add")


# ── EditError: unclosed front block ─────────────────────────────────────


def test_edit_error_unclosed_front_block() -> None:
    """Unclosed front matter raises EditError with exact message."""
    text = "---\ntype: task\nsome body\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {}, "add")


# ── EditError: repeated known key ───────────────────────────────────────


def test_edit_error_repeated_known_key() -> None:
    """Repeated known key in front matter raises EditError."""
    text = "---\ntype: task\ntype: task\n---\nbody\n"
    with pytest.raises(EditError, match=r"That note can't be changed here."):
        changed_text(text, {}, "add")


# ── EditError: exceeding MAX_NOTE_BYTES ──────────────────────────────────


def test_edit_error_exceeds_max_bytes() -> None:
    """Appending to a valid body that would exceed MAX_NOTE_BYTES raises."""
    prefix = "# Café 🌱\n"
    suffix = "\n\nadd\n"
    pad = "x" * (MAX_NOTE_BYTES - len((prefix + suffix).encode("utf-8")) + 1)
    text = prefix + pad
    # Verify input fits
    assert len(text.encode("utf-8")) <= MAX_NOTE_BYTES
    # Verify result would exceed by exactly one byte
    assert len((text + suffix).encode("utf-8")) == MAX_NOTE_BYTES + 1
    with pytest.raises(EditError) as exc_info:
        changed_text(text, {}, "add")
    assert str(exc_info.value) == "That note can't be changed here."


def test_exact_limit_ascii_padding() -> None:
    """Exact byte-limit result passes with ASCII padding and short heading."""
    prefix = "# Fix\n"
    suffix = "\n\nadd\n"
    pad = "x" * (MAX_NOTE_BYTES - len((prefix + suffix).encode("utf-8")))
    text = prefix + pad
    result = changed_text(text, {}, "add")
    assert result == text + suffix
    assert len(result.encode("utf-8")) == MAX_NOTE_BYTES


def test_exact_limit_utf8_data() -> None:
    """Exact byte-limit result passes with real UTF-8 data and short heading."""
    prefix = "# Café 🌱\n"
    suffix = "\n\nadd\n"
    pad = "x" * (MAX_NOTE_BYTES - len((prefix + suffix).encode("utf-8")))
    text = prefix + pad
    result = changed_text(text, {}, "add")
    assert result == text + suffix
    assert len(result.encode("utf-8")) == MAX_NOTE_BYTES
