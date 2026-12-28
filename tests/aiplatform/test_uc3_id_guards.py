"""Tests for refusing unrecorded ids and linked deletion targets in the change journal."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes as journal
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault

FIXED_NOW = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


def _make_change_id() -> str:
    """Return a valid but nonexistent change id."""
    return "chg-20250101-000000-aaaaaa"


def _invalid_traversal() -> str:
    """Return an invalid traversal path for notes."""
    return "../x"


class TestUndoUnrecorded:
    """Tests for journal.undo refusing unrecorded change ids."""

    def test_vault_has_class_dirs(self, tmp_path: Path) -> None:
        """Vault contains directories for every DataClass."""
        vault = _build_vault(tmp_path)
        for cls in DataClass:
            assert (vault / layout.CLASS_DIRS[cls]).is_dir()

    def test_nonexistent_change_id_raises(self, tmp_path: Path) -> None:
        """Undo with a valid but nonexistent change id raises journal.ChangeError."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.undo(vault, change_id, actor="owner", now=FIXED_NOW)

    def test_invalid_traversal_in_undo_raises(self, tmp_path: Path) -> None:
        """Undo with an invalid traversal path raises journal.ChangeError."""
        vault = _build_vault(tmp_path)
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.undo(vault, _invalid_traversal(), actor="owner", now=FIXED_NOW)


class TestForgetUnrecorded:
    """Tests for journal.forget refusing unrecorded change ids."""

    def test_nonexistent_change_id_raises(self, tmp_path: Path) -> None:
        """Forget with a valid but nonexistent change id raises journal.ChangeError."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.forget(vault, change_id)

    def test_invalid_traversal_in_forget_raises(self, tmp_path: Path) -> None:
        """Forget with an invalid traversal path raises journal.ChangeError."""
        vault = _build_vault(tmp_path)
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.forget(vault, _invalid_traversal())


class TestForgetSymlink:
    """Tests for journal.forget refusing symbolic link deletion targets."""

    def test_forget_symlink_raises_and_preserves(self, tmp_path: Path) -> None:
        """Forget on a symbolic link named like a change record raises and preserves."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        changes_dir = vault / layout.SYSTEM / journal.FOLDER
        changes_dir.mkdir(parents=True, exist_ok=True)
        link = changes_dir / f"{change_id}.json"
        target = tmp_path / "target.json"
        target.write_bytes(b"link target content")
        os.symlink(target, link)
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.forget(vault, change_id)
        assert link.is_symlink()
        assert target.exists()

    def test_forget_hardlink_raises_and_preserves(self, tmp_path: Path) -> None:
        """Forget on a hard-linked regular file raises and preserves both names."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        changes_dir = vault / layout.SYSTEM / journal.FOLDER
        changes_dir.mkdir(parents=True, exist_ok=True)
        target = tmp_path / "shared.json"
        target.write_bytes(b"shared content")
        link = changes_dir / f"{change_id}.json"
        os.link(target, link)
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.forget(vault, change_id)
        assert link.exists()
        assert target.exists()
        assert target.read_bytes() == b"shared content"


class TestUndoNoChange:
    """Tests for journal.undo leaving filesystem unchanged on unrecorded id."""

    def test_nonexistent_id_no_changes(self, tmp_path: Path) -> None:
        """Undo with unrecorded id leaves no filesystem changes."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        changes_dir = vault / layout.SYSTEM / journal.FOLDER
        changes_dir.mkdir(parents=True, exist_ok=True)
        existing = changes_dir / "chg-20250101-000000-bbbbbb.json"
        existing.write_bytes(b"existing record")
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.undo(vault, change_id, actor="owner", now=FIXED_NOW)
        assert existing.read_bytes() == b"existing record"


class TestForgetNoChange:
    """Tests for journal.forget leaving filesystem unchanged on unrecorded id."""

    def test_nonexistent_id_no_changes(self, tmp_path: Path) -> None:
        """Forget with unrecorded id leaves no filesystem changes."""
        vault = _build_vault(tmp_path)
        change_id = _make_change_id()
        changes_dir = vault / layout.SYSTEM / journal.FOLDER
        changes_dir.mkdir(parents=True, exist_ok=True)
        existing = changes_dir / "chg-20250101-000000-bbbbbb.json"
        existing.write_bytes(b"existing record")
        with pytest.raises(journal.ChangeError, match=r"^That change isn't recorded.$"):
            journal.forget(vault, change_id)
        assert existing.read_bytes() == b"existing record"
