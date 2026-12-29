"""Tests for refusing an untrusted writer in the records directory."""

import os
from pathlib import Path

import pytest

from aiplatform.aivault.changes import FOLDER, Change, ChangeError, Edit, load, recent, save
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout


def _build_vault(tmp_path: Path) -> Path:
    """Build a vault with _system and all class subfolders."""
    vault = tmp_path / "vault"
    vault.mkdir()
    system = vault / layout.SYSTEM
    system.mkdir()
    for cls in DataClass:
        class_dir = vault / layout.CLASS_DIRS[cls]
        class_dir.mkdir()
        for sub in layout.SUBDIRS[cls]:
            (class_dir / sub).mkdir()
    return vault


def _make_change(
    cls: DataClass = DataClass.PUBLIC,
    kind: str = "edit",
    state: str = "started",
    edits: tuple[Edit, ...] | None = None,
    change_id: str = "chg-20250101-000000-aaaaaa",
) -> Change:
    """A minimal change record."""
    if edits is None:
        edits = ()
    return Change(
        id=change_id,
        at="2025-01-01T00:00:00+00:00",
        actor="owner",
        kind=kind,
        cls=cls,
        edits=edits,
        state=state,
    )


class TestUntrustedDirectory:
    """Tests for refusing an untrusted writer in the records directory."""

    def test_save_again_with_untrusted_dir_raises(self, tmp_path: Path) -> None:
        """Saving again with changed contents raises ChangeError without chaining."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(edits=(Edit(rel="notes/hello.md", before=None, after="first text"),))
        save(vault, change1)

        # Make the changes directory world-writable (untrusted)
        folder = vault / layout.SYSTEM / FOLDER
        os.chmod(folder, 0o777)

        change2 = _make_change(
            change_id="chg-20250101-000001-bbbbbb",
            edits=(Edit(rel="notes/hello.md", before=None, after="second text"),),
        )
        with pytest.raises(
            ChangeError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change2)

        # Original bytes preserved
        orig_folder = vault / layout.SYSTEM / FOLDER
        json_files = list(orig_folder.glob("*.json"))
        assert len(json_files) == 1
        assert json_files[0].name == f"{change1.id}.json"

    def test_load_refuses_untrusted_dir(self, tmp_path: Path) -> None:
        """load refuses a record when the directory is world-writable."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(edits=(Edit(rel="notes/hello.md", before=None, after="first text"),))
        save(vault, change1)

        # Make the changes directory world-writable (untrusted)
        folder = vault / layout.SYSTEM / FOLDER
        os.chmod(folder, 0o777)

        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            load(vault, change1.id)

    def test_recent_returns_empty_with_untrusted_dir(self, tmp_path: Path) -> None:
        """recent returns [] when the directory is world-writable."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(edits=(Edit(rel="notes/hello.md", before=None, after="first text"),))
        save(vault, change1)

        # Make the changes directory world-writable (untrusted)
        folder = vault / layout.SYSTEM / FOLDER
        os.chmod(folder, 0o777)

        result = recent(vault, [DataClass.PUBLIC])
        assert result == []

    def test_restore_mode_allows_load(self, tmp_path: Path) -> None:
        """Reverting the folder to 0o700 allows the original change to be loaded."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(edits=(Edit(rel="notes/hello.md", before=None, after="first text"),))
        save(vault, change1)

        # Make the changes directory world-writable (untrusted)
        folder = vault / layout.SYSTEM / FOLDER
        os.chmod(folder, 0o777)

        # Verify load fails with untrusted dir
        with pytest.raises(ChangeError, match=r"That change's record can't be read."):
            load(vault, change1.id)

        # Restore the folder to trusted mode
        os.chmod(folder, 0o700)

        # Now the original change should be loadable
        loaded = load(vault, change1.id)
        assert loaded.id == change1.id
        assert loaded.edits == change1.edits
