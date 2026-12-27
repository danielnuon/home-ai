"""Tests for the vault watcher detecting in-place note changes via ctime."""

import os
import time
from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import watch
from aiplatform.vault.layout import class_dir


class _FakeStat:
    """A minimal stat_result-like object that can be patched in os.lstat."""

    __slots__ = (
        "st_atime_ns",
        "st_ctime_ns",
        "st_dev",
        "st_gid",
        "st_ino",
        "st_mode",
        "st_mtime_ns",
        "st_nlink",
        "st_size",
        "st_uid",
    )

    def __init__(self, real: os.stat_result, ctime_offset: int = 0) -> None:
        self.st_mode = real.st_mode
        self.st_ino = real.st_ino
        self.st_dev = real.st_dev
        self.st_nlink = real.st_nlink
        self.st_uid = real.st_uid
        self.st_gid = real.st_gid
        self.st_size = real.st_size
        self.st_atime_ns = real.st_atime_ns
        self.st_mtime_ns = real.st_mtime_ns
        self.st_ctime_ns = real.st_ctime_ns + ctime_offset

    def __getitem__(self, i: int) -> int:
        return (
            self.st_mode,
            self.st_ino,
            self.st_dev,
            self.st_nlink,
            self.st_uid,
            self.st_gid,
            self.st_size,
            self.st_atime_ns,
            self.st_mtime_ns,
            self.st_ctime_ns,
        )[i]

    def __len__(self) -> int:
        return 10


class TestInPlaceChangeDetectsCtime:
    """A note changed in place gets a new watcher stamp."""

    def test_in_place_change_triggers_changed(self, tmp_path: Path) -> None:
        """Replacing note content with equal-length text restores mtimes.

        changed still returns PUBLIC because the note's ctime moved forward.
        """
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)

        note = cls_dir / "note.md"
        note.write_bytes(b"abcde")

        # Create a probe file well outside the class folder.
        probe = tmp_path / "probe.txt"

        # Save original mtimes.
        note_mtime = os.lstat(note).st_mtime_ns
        folder_mtime = os.lstat(cls_dir).st_mtime_ns

        # Get starting stamps.
        _, stamps = watch.changed(tmp_path, {})

        # Wait for the probe to have st_ctime_ns strictly later than both
        # the note and class folder. Poll briefly up to 2 seconds.
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            probe.touch()
            probe_ctime = os.lstat(probe).st_ctime_ns
            if probe_ctime > note_mtime and probe_ctime > folder_mtime:
                break
            time.sleep(0.05)

        # Replace note content with equal-length text.
        note.write_bytes(b"fghij")

        # Restore modified times of the note and folder.
        os.utime(note, ns=(note_mtime, note_mtime))
        os.utime(cls_dir, ns=(folder_mtime, folder_mtime))

        # changed should return exactly PUBLIC.
        changed_classes, stamps = watch.changed(tmp_path, stamps)
        assert changed_classes == [DataClass.PUBLIC]

        # Calling again with the result should return no changes.
        changed_classes, _ = watch.changed(tmp_path, stamps)
        assert changed_classes == []

    def test_stamp_picks_larger_ctime_or_mtime(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """stamp[1] picks the larger of ctime and mtime for each note."""
        cls_dir = class_dir(tmp_path, DataClass.PUBLIC)
        cls_dir.mkdir(parents=True)

        note = cls_dir / "note.md"
        note.write_bytes(b"abc")

        real_lstat = os.lstat

        def patched_lstat_ctime_larger(path: str | Path) -> os.stat_result:
            info = real_lstat(path)
            if str(path) == str(note):
                return _FakeStat(info, ctime_offset=100)
            return info

        monkeypatch.setattr("aiplatform.vault.watch.os.lstat", patched_lstat_ctime_larger)

        _count, newest, _size = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert newest == os.stat(note).st_mtime_ns + 100

        def patched_lstat_ctime_smaller(path: str | Path) -> os.stat_result:
            info = real_lstat(path)
            if str(path) == str(note):
                return _FakeStat(info, ctime_offset=-100)
            return info

        monkeypatch.setattr("aiplatform.vault.watch.os.lstat", patched_lstat_ctime_smaller)

        _count, newest, _size = watch.stamp(tmp_path, DataClass.PUBLIC)
        assert newest == os.stat(note).st_mtime_ns
