"""Tests for rejecting an invalid edit set before touching any notes or records."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.aivault.changes import ChangeError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault

FIXED_NOW = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


def _edits(*pairs: tuple[str, str | None, str | None]) -> tuple[journal.Edit, ...]:
    """Build a tuple of Edit objects from (rel, before, after) triples."""
    return tuple(journal.Edit(rel=p[0], before=p[1], after=p[2]) for p in pairs)


class TestInvalidChange:
    """Reject invalid edits before any notes or records are touched."""

    def test_no_edits(self, tmp_path: Path) -> None:
        """Zero edits is rejected."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=(),
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_too_many_edits(self, tmp_path: Path) -> None:
        """21 edits exceeds MAX_EDITS."""
        vault = _build_vault(tmp_path)
        edits = _edits(*((f"notes/e{i}.md", None, f"content {i}") for i in range(21)))
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_duplicate_paths(self, tmp_path: Path) -> None:
        """Duplicate paths in edits are rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "first"),
            ("notes/a.md", None, "second"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_equal_text(self, tmp_path: Path) -> None:
        """Same before and after text is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", "same", "same"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_both_before_and_after_none(self, tmp_path: Path) -> None:
        """An edit with both before and after None is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, None),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_traversal_outside(self, tmp_path: Path) -> None:
        """Path traversal ../outside.md is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("../outside.md", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_bad_suffix(self, tmp_path: Path) -> None:
        """A path not ending in .md is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.txt", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_one_invalid_after_valid(self, tmp_path: Path) -> None:
        """One invalid edit among valid ones is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "first"),
            ("notes/b.md", None, None),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_invalid_actor(self, tmp_path: Path) -> None:
        """An unknown actor is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="hacker",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_invalid_kind(self, tmp_path: Path) -> None:
        """An unknown kind is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="malware",
                now=FIXED_NOW,
            )

    def test_malformed_action_id(self, tmp_path: Path) -> None:
        """A malformed action id is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
                action="BAD-ID",
            )

    def test_malformed_undoes_id(self, tmp_path: Path) -> None:
        """A malformed undoes id is rejected."""
        vault = _build_vault(tmp_path)
        edits = _edits(
            ("notes/a.md", None, "content"),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
                undoes="BAD-ID",
            )

    def test_max_note_bytes_over(self, tmp_path: Path) -> None:
        """A string one UTF-8 byte over notes.MAX_NOTE_BYTES is rejected."""
        vault = _build_vault(tmp_path)
        # Use a character that is 2 bytes in UTF-8 so that character count
        # is below the limit but bytes exceed it.
        long_text = "é" * (journal.notes.MAX_NOTE_BYTES // 2 + 1)
        edits = _edits(
            ("notes/a.md", None, long_text),
        )
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=edits,
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )

    def test_no_record_created(self, tmp_path: Path) -> None:
        """No record file is created when commit fails validation."""
        vault = _build_vault(tmp_path)
        journal_root = vault / layout.SYSTEM / journal.FOLDER
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=(),
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )
        assert not journal_root.exists()

    def test_no_other_files_created(self, tmp_path: Path) -> None:
        """No other new files are created when commit fails validation."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ChangeError, match=r"That change isn't valid."):
            journal.commit(
                vault,
                DataClass.PUBLIC,
                edits=(),
                actor="owner",
                kind="edit",
                now=FIXED_NOW,
            )
        # Only the original class dirs should exist, no new files
        vault_files = list(vault.rglob("*"))
        actual_paths = {f for f in vault_files if f.is_file()}
        assert not actual_paths
