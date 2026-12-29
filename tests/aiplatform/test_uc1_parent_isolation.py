"""Tests for parent isolation in the change journal (uc1-parent-isolation)."""

import json
import os
import shutil
from pathlib import Path

import pytest

from aiplatform.aivault.changes import FOLDER, ChangeError, Edit, load, recent, save
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _make_change


class TestSaveParentSymlink:
    """Tests for save when the parent _system is a symlink."""

    def test_system_as_symlink_refused(self, tmp_path: Path) -> None:
        """_system replaced by a symlink to an empty folder: refused, target stays empty."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Create an empty second folder under tmp_path
        other = tmp_path / "other"
        other.mkdir()

        # Replace _system with a symlink to the other folder
        shutil.rmtree(system)
        system.symlink_to(other)

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change)

        # The symlink target stays entirely empty
        files = list(other.iterdir())
        assert len(files) == 0

    def test_system_as_symlink_no_exception_cause(self, tmp_path: Path) -> None:
        """The ChangeError has no exception cause (from None)."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        other = tmp_path / "other"
        other.mkdir()

        shutil.rmtree(system)
        system.symlink_to(other)

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ) as exc_info:
            save(vault, change)
        assert exc_info.value.__cause__ is None

    def test_no_deletion_of_target_contents(self, tmp_path: Path) -> None:
        """Save failure with symlink target does not delete target contents."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Create an empty second folder with a file
        other = tmp_path / "other"
        other.mkdir()
        (other / "existing.txt").write_text("do not delete")

        # Replace _system with a symlink to the other folder
        shutil.rmtree(system)
        system.symlink_to(other)

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change)

        # The target file must still exist
        assert (other / "existing.txt").read_text() == "do not delete"


class TestLoadRecentSymlinkSystem:
    """Tests for load and recent when _system is a symlink."""

    def test_load_when_system_is_symlink(self, tmp_path: Path) -> None:
        """load when _system is a symlink to a renamed folder: link target must not be read."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Build class folders
        for cls in DataClass:
            class_dir = vault / layout.CLASS_DIRS[cls]
            class_dir.mkdir()
            for sub in layout.SUBDIRS[cls]:
                (class_dir / sub).mkdir()

        # Create a valid change record in a "real" folder that will become the symlink target
        real_system = tmp_path / "real_system"
        real_system.mkdir()
        real_changes = real_system / FOLDER
        real_changes.mkdir()

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        filepath = real_changes / f"{change.id}.json"
        filepath.write_text(
            json.dumps(
                {
                    "version": 1,
                    "id": change.id,
                    "at": change.at,
                    "actor": change.actor,
                    "kind": change.kind,
                    "cls": change.cls.name.lower(),
                    "edits": [{"rel": "notes/test.md", "before": None, "after": "sentinel"}],
                    "action": change.action,
                    "undoes": change.undoes,
                    "state": change.state,
                }
            )
        )

        # Rename the real _system and replace it with a symlink
        os.rename(system, tmp_path / "old_system")
        system.symlink_to(real_system)

        # load raises ChangeError for unreadable record through symlink
        with pytest.raises(ChangeError, match=r"That change's record can't be read.") as exc_info:
            load(vault, change.id)
        assert exc_info.value.__cause__ is None

    def test_recent_when_system_is_symlink(self, tmp_path: Path) -> None:
        """recent when _system is a symlink: linked record must not be listed."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Build class folders
        for cls in DataClass:
            class_dir = vault / layout.CLASS_DIRS[cls]
            class_dir.mkdir()
            for sub in layout.SUBDIRS[cls]:
                (class_dir / sub).mkdir()

        # Create a valid change record in a "real" folder that will become the symlink target
        real_system = tmp_path / "real_system"
        real_system.mkdir()
        real_changes = real_system / FOLDER
        real_changes.mkdir()

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        filepath = real_changes / f"{change.id}.json"
        filepath.write_text(
            json.dumps(
                {
                    "version": 1,
                    "id": change.id,
                    "at": change.at,
                    "actor": change.actor,
                    "kind": change.kind,
                    "cls": change.cls.name.lower(),
                    "edits": [{"rel": "notes/test.md", "before": None, "after": "sentinel"}],
                    "action": change.action,
                    "undoes": change.undoes,
                    "state": change.state,
                }
            )
        )

        # Rename the real _system and replace it with a symlink
        os.rename(system, tmp_path / "old_system")
        system.symlink_to(real_system)

        # recent should return empty list (linked record must not be listed)
        result = recent(vault, [DataClass.PUBLIC])
        assert result == []


class TestLoadRecentSymlinkChanges:
    """Tests for load and recent when the changes folder is a symlink."""

    def test_load_when_changes_folder_is_symlink(self, tmp_path: Path) -> None:
        """load when changes/ folder is a symlink: link target must not be read."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Build class folders
        for cls in DataClass:
            class_dir = vault / layout.CLASS_DIRS[cls]
            class_dir.mkdir()
            for sub in layout.SUBDIRS[cls]:
                (class_dir / sub).mkdir()

        # Create a valid change record in a "real" folder that will become the symlink target
        real_changes = tmp_path / "real_changes"
        real_changes.mkdir()

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        filepath = real_changes / f"{change.id}.json"
        filepath.write_text(
            json.dumps(
                {
                    "version": 1,
                    "id": change.id,
                    "at": change.at,
                    "actor": change.actor,
                    "kind": change.kind,
                    "cls": change.cls.name.lower(),
                    "edits": [{"rel": "notes/test.md", "before": None, "after": "sentinel"}],
                    "action": change.action,
                    "undoes": change.undoes,
                    "state": change.state,
                }
            )
        )

        # Replace the changes folder with a symlink
        changes_dir = system / FOLDER
        changes_dir.mkdir()
        shutil.rmtree(changes_dir)
        changes_dir.symlink_to(real_changes)

        # load raises ChangeError for unreadable record through symlink
        with pytest.raises(ChangeError, match=r"That change's record can't be read.") as exc_info:
            load(vault, change.id)
        assert exc_info.value.__cause__ is None

    def test_recent_when_changes_folder_is_symlink(self, tmp_path: Path) -> None:
        """recent when changes/ folder is a symlink: linked record must not be listed."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Build class folders
        for cls in DataClass:
            class_dir = vault / layout.CLASS_DIRS[cls]
            class_dir.mkdir()
            for sub in layout.SUBDIRS[cls]:
                (class_dir / sub).mkdir()

        # Create a valid change record in a "real" folder that will become the symlink target
        real_changes = tmp_path / "real_changes"
        real_changes.mkdir()

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))
        filepath = real_changes / f"{change.id}.json"
        filepath.write_text(
            json.dumps(
                {
                    "version": 1,
                    "id": change.id,
                    "at": change.at,
                    "actor": change.actor,
                    "kind": change.kind,
                    "cls": change.cls.name.lower(),
                    "edits": [{"rel": "notes/test.md", "before": None, "after": "sentinel"}],
                    "action": change.action,
                    "undoes": change.undoes,
                    "state": change.state,
                }
            )
        )

        # Replace the changes folder with a symlink
        changes_dir = system / FOLDER
        changes_dir.mkdir()
        shutil.rmtree(changes_dir)
        changes_dir.symlink_to(real_changes)

        # recent should return empty list (linked record must not be listed)
        result = recent(vault, [DataClass.PUBLIC])
        assert result == []


class TestLoadMissingRecord:
    """Tests for load when a record is genuinely missing."""

    def test_load_missing_record_in_non_linked_dir(self, tmp_path: Path) -> None:
        """load with a valid id but no record: ChangeError with __cause__ is None."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()

        # Build class folders
        for cls in DataClass:
            class_dir = vault / layout.CLASS_DIRS[cls]
            class_dir.mkdir()
            for sub in layout.SUBDIRS[cls]:
                (class_dir / sub).mkdir()

        change = _make_change(edits=(Edit("notes/test.md", None, "sentinel"),))

        # load raises ChangeError for missing record
        with pytest.raises(ChangeError, match=r"That change isn't recorded.") as exc_info:
            load(vault, change.id)
        assert exc_info.value.__cause__ is None
