"""Tests for the vault watcher module (stamp and changed)."""

import os
import time
from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import watch
from aiplatform.vault.layout import class_dir


def _write_note(path: Path, content: str) -> None:
    """Write content to a note file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode())


class TestStamp:
    """Tests for the stamp function."""

    def test_missing_class_folder(self, tmp_path: Path) -> None:
        """A missing class folder gives (0, 0, 0)."""
        result = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert result == (0, 0, 0)

    def test_two_notes_count_and_size(self, tmp_path: Path) -> None:
        """Two notes give a count of 2 and a size equal to the sum of their byte lengths."""
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        note1 = cls_dir / "note1.md"
        note2 = cls_dir / "note2.md"
        _write_note(note1, "hello")
        _write_note(note2, "world!")
        result = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert result[0] == 2
        assert result[2] == len("hello") + len("world!")

    def test_txt_hidden_git_not_counted(self, tmp_path: Path) -> None:
        """A .txt file, a .hidden.md file and a note inside a .git folder are not counted."""
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        _write_note(cls_dir / "readme.txt", "not a note")
        _write_note(cls_dir / ".hidden.md", "hidden")
        git_dir = cls_dir / ".git"
        git_dir.mkdir()
        _write_note(git_dir / "config.md", "git config")
        result = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert result[0] == 0

    def test_symlink_not_counted(self, tmp_path: Path) -> None:
        """A symlink to a note (os.symlink) is not counted."""
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        real_note = cls_dir / "real.md"
        _write_note(real_note, "real content")
        link_note = cls_dir / "link.md"
        os.symlink(real_note, link_note)
        result = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert result[0] == 1

    def test_utime_changes_stamp(self, tmp_path: Path) -> None:
        """Rewriting a note with os.utime(path, ns=(t, t + 5_000_000_000)) changes the stamp."""
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        note = cls_dir / "note.md"
        _write_note(note, "content")
        stamp1 = watch.stamp(tmp_path, DataClass.PUBLIC)
        t = int(time.time_ns())
        os.utime(note, ns=(t, t + 5_000_000_000))
        stamp2 = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert stamp1 != stamp2


class TestChanged:
    """Tests for the changed function."""

    def test_changed_enum_order_and_no_change(self, tmp_path: Path) -> None:
        """changed(root, {}) returns all classes; re-call returns []; add note returns PUBLIC."""
        # First call: no class folders exist, all are changed
        changed_classes, new_stamps = watch.changed(tmp_path, {})
        assert changed_classes == list(DataClass)
        assert all(s == (0, 0, 0) for s in new_stamps.values())

        # Second call: nothing changed
        changed_classes2, _ = watch.changed(tmp_path, new_stamps)
        assert changed_classes2 == []

        # Add a note under PUBLIC
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        _write_note(cls_dir / "new_note.md", "new")

        # Third call: only PUBLIC should be changed
        changed_classes3, _ = watch.changed(tmp_path, new_stamps)
        assert changed_classes3 == [DataClass.PUBLIC]

    def test_max_files_limit(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        """With monkeypatch.setattr(watch, "MAX_FILES", 2) and 3 notes, the count is 2."""
        monkeypatch.setattr(watch, "MAX_FILES", 2)
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)
        for i in range(3):
            _write_note(cls_dir / f"note{i}.md", f"content{i}")
        result = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert result[0] == 2


def test_a_rename_changes_the_stamp(tmp_path: Path) -> None:
    """Same count, size and file mtime after a rename: the folder's mtime moves the stamp."""
    folder = class_dir(tmp_path, DataClass.INTERNAL) / "notes"
    folder.mkdir(parents=True)
    note = folder / "a.md"
    note.write_text("x")
    os.utime(note, ns=(1, 1))
    os.utime(folder, ns=(1, 1))
    os.utime(folder.parent, ns=(1, 1))
    before = watch.stamp(tmp_path, DataClass.INTERNAL)
    # Use the filesystem clock as the rename barrier.
    max_ns = max(
        os.stat(note).st_ctime_ns,
        os.stat(note).st_mtime_ns,
        os.stat(folder).st_ctime_ns,
        os.stat(folder).st_mtime_ns,
        os.stat(folder.parent).st_ctime_ns,
        os.stat(folder.parent).st_mtime_ns,
    )
    probe = tmp_path / "probe"
    deadline = time.monotonic() + 2
    while True:
        probe.touch()
        if os.stat(probe).st_ctime_ns > max_ns:
            break
        if time.monotonic() > deadline:
            pytest.fail("probe st_ctime_ns did not exceed the clock maximum within 2s")
        time.sleep(0.01)
    note.rename(folder / "b.md")
    assert watch.stamp(tmp_path, DataClass.INTERNAL) != before


def test_an_unreadable_note_is_skipped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A PermissionError on one note skips it instead of ending the indexer's pass."""
    folder = class_dir(tmp_path, DataClass.PUBLIC) / "notes"
    folder.mkdir(parents=True)
    (folder / "a.md").write_text("x")
    (folder / "b.md").write_text("yy")
    real = os.lstat

    def lstat(path: str | Path) -> os.stat_result:
        if str(path).endswith("a.md"):
            raise PermissionError(path)
        return real(path)

    monkeypatch.setattr("aiplatform.vault.watch.os.lstat", lstat)
    count, _, size = watch.stamp(tmp_path, DataClass.PUBLIC)
    assert (count, size) == (1, 2)
