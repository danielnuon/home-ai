"""Tests for read_note and save in the change journal."""

import fcntl
import json
import os
import shutil
import stat
from pathlib import Path

import pytest

from aiplatform.aivault.changes import FOLDER, Change, Edit, read_note, save
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes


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


def _write_note_raw(vault: Path, cls: DataClass, rel: str, data: bytes) -> None:
    """Write raw bytes directly to a note path on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    parts = rel.rsplit("/", 1)
    if len(parts) == 2:
        (class_dir / parts[0]).mkdir(parents=True, exist_ok=True)
    filepath = class_dir / rel
    filepath.write_bytes(data)


class TestReadNote:
    """Tests for read_note."""

    def test_exact_text_with_crlf_and_unicode(self, tmp_path: Path) -> None:
        r"""A note with \\r\\n and é comes back exactly."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/hello.md"
        text = "line1\r\nline2\r\né\r\n"
        _write_note_raw(vault, cls, rel, text.encode("utf-8"))
        result = read_note(vault, cls, rel)
        assert result == text

    def test_missing_note_returns_none(self, tmp_path: Path) -> None:
        """A missing note gives None."""
        vault = _build_vault(tmp_path)
        result = read_note(vault, DataClass.PUBLIC, "notes/missing.md")
        assert result is None

    def test_missing_folder_returns_none(self, tmp_path: Path) -> None:
        """A missing folder on the way gives None."""
        vault = tmp_path / "vault"
        vault.mkdir()
        result = read_note(vault, DataClass.PUBLIC, "notes/deep/nested.md")
        assert result is None

    def test_path_traversal_raises(self, tmp_path: Path) -> None:
        """../x.md raises the fixed sentence."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, DataClass.PUBLIC, "../x.md")

    def test_symbolic_link_raises(self, tmp_path: Path) -> None:
        """A symbolic link raises the fixed sentence."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "real.md"
        target.write_text("real")
        link = notes_dir / "link.md"
        link.symlink_to(target)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, DataClass.PUBLIC, "link.md")

    def test_hard_linked_note_raises(self, tmp_path: Path) -> None:
        """A hard-linked note raises the fixed sentence."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "real.md"
        target.write_bytes(b"hard link")
        link = notes_dir / "hard.md"
        os.link(target, link)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, DataClass.PUBLIC, "hard.md")

    def test_one_byte_over_limit_raises(self, tmp_path: Path) -> None:
        """One byte over the limit raises the fixed sentence."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/long.md"
        data = b"x" * (notes.MAX_NOTE_BYTES + 1)
        _write_note_raw(vault, cls, rel, data)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, cls, rel)

    def test_non_utf8_raises(self, tmp_path: Path) -> None:
        """Non-UTF-8 bytes raise the fixed sentence."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/bad.md"
        _write_note_raw(vault, cls, rel, b"\xff\xfe")
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, cls, rel)


class TestSave:
    """Tests for save."""

    def test_save_move_record(self, tmp_path: Path) -> None:
        """The file read with json.loads is the exact expected object for a move."""
        vault = _build_vault(tmp_path)
        edits = (
            Edit(rel="notes/new.md", before=None, after="new text"),
            Edit(rel="notes/old.md", before="old text", after=None),
        )
        change = _make_change(edits=edits)
        save(vault, change)

        filepath = vault / layout.SYSTEM / FOLDER / f"{change.id}.json"
        assert filepath.exists()
        with open(filepath) as f:
            obj = json.loads(f.read())
        assert obj["version"] == 1
        assert obj["id"] == change.id
        assert obj["at"] == change.at
        assert obj["actor"] == change.actor
        assert obj["kind"] == change.kind
        assert obj["cls"] == change.cls.name.lower()
        assert len(obj["edits"]) == 2
        assert obj["edits"][0] == {"rel": "notes/new.md", "before": None, "after": "new text"}
        assert obj["edits"][1] == {"rel": "notes/old.md", "before": "old text", "after": None}

    def test_folder_and_file_modes(self, tmp_path: Path) -> None:
        """The folder has mode 0o700 and the file 0o600."""
        vault = _build_vault(tmp_path)
        change = _make_change()
        save(vault, change)

        folder = vault / layout.SYSTEM / FOLDER
        file_path = folder / f"{change.id}.json"

        folder_stat = os.stat(folder)
        assert stat.S_IMODE(folder_stat.st_mode) == 0o700

        file_stat = os.stat(file_path)
        assert stat.S_IMODE(file_stat.st_mode) == 0o600

    def test_same_id_replaces(self, tmp_path: Path) -> None:
        """Saving the same id with state done replaces it, and the folder holds just that one file."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(state="started")
        save(vault, change1)

        change2 = _make_change(state="done")
        save(vault, change2)

        folder = vault / layout.SYSTEM / FOLDER
        files = [f for f in folder.iterdir() if not f.name.startswith(".")]
        assert len(files) == 1
        assert files[0].name == f"{change2.id}.json"

        with open(files[0]) as f:
            obj = json.loads(f.read())
        assert obj["state"] == "done"

    def test_os_fsync_raises(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.fsync or os.replace raising OSError gives the fixed sentence."""
        monkeypatch.delattr(fcntl, "F_FULLFSYNC", raising=False)
        vault = _build_vault(tmp_path)
        change = _make_change()

        def failing_fsync(fd: int) -> None:
            raise OSError("disk error")

        monkeypatch.setattr(os, "fsync", failing_fsync)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change)

        folder = vault / layout.SYSTEM / FOLDER
        # No .tmp file left
        tmp_files = list(folder.glob(".*.tmp"))
        assert len(tmp_files) == 0
        # No .json file either
        json_files = list(folder.glob("*.json"))
        assert len(json_files) == 0

    def test_os_replace_raises(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.replace raising OSError gives the fixed sentence."""
        vault = _build_vault(tmp_path)

        # First save a record so there's an existing record
        change1 = _make_change()
        save(vault, change1)

        change2 = _make_change(change_id="chg-20250101-000001-bbbbbb")

        def failing_replace(*args, **kwargs):
            raise OSError("replace error")

        monkeypatch.setattr(os, "replace", failing_replace)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change2)

        folder = vault / layout.SYSTEM / FOLDER
        # No .tmp file left
        tmp_files = list(folder.glob(".*.tmp"))
        assert len(tmp_files) == 0
        # Earlier record of change1 is unchanged
        existing = folder / f"{change1.id}.json"
        assert existing.exists()

    def test_system_as_symlink_refused(self, tmp_path: Path) -> None:
        """_system/changes as a symbolic link to another folder: refused, and that folder stays empty."""
        vault = tmp_path / "vault"
        vault.mkdir()
        system = vault / layout.SYSTEM
        system.mkdir()
        changes_dir = system / FOLDER
        changes_dir.mkdir()

        # Replace the changes_dir with a symlink
        shutil.rmtree(changes_dir)
        other = tmp_path / "other"
        other.mkdir()
        changes_dir.symlink_to(other)

        change = _make_change()
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change)

        # The symlink target stays empty
        files = list(other.iterdir())
        assert len(files) == 0

    def test_symbolic_link_via_notes_path_raises(self, tmp_path: Path) -> None:
        """A symbolic link via notes/ raises the fixed sentence (not path refusal)."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "real.md"
        target.write_text("real")
        link = notes_dir / "link.md"
        link.symlink_to(target)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, DataClass.PUBLIC, "notes/link.md")

    def test_hard_linked_note_via_notes_path_raises(self, tmp_path: Path) -> None:
        """A hard-linked note via notes/ raises the fixed sentence (not path refusal)."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "real.md"
        target.write_bytes(b"hard link")
        link = notes_dir / "hard.md"
        os.link(target, link)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            read_note(vault, DataClass.PUBLIC, "notes/hard.md")

    def test_save_move_record_full_dict(self, tmp_path: Path) -> None:
        """The file read with json.loads is the exact expected dict with action, undoes, state."""
        vault = _build_vault(tmp_path)
        edits = (
            Edit(rel="notes/new.md", before=None, after="new text"),
            Edit(rel="notes/old.md", before="old text", after=None),
        )
        change = _make_change(edits=edits)
        save(vault, change)

        filepath = vault / layout.SYSTEM / FOLDER / f"{change.id}.json"
        assert filepath.exists()
        with open(filepath) as f:
            obj = json.loads(f.read())
        expected = {
            "version": 1,
            "id": change.id,
            "at": change.at,
            "actor": change.actor,
            "kind": change.kind,
            "cls": change.cls.name.lower(),
            "edits": [
                {"rel": "notes/new.md", "before": None, "after": "new text"},
                {"rel": "notes/old.md", "before": "old text", "after": None},
            ],
            "action": change.action,
            "undoes": change.undoes,
            "state": change.state,
        }
        assert obj == expected

    def test_same_id_replaces_all_files(self, tmp_path: Path) -> None:
        """Saving the same id replaces it; folder holds only that one file, no hidden ones."""
        vault = _build_vault(tmp_path)
        change1 = _make_change(state="started")
        save(vault, change1)

        # Pre-create a leftover .tmp file
        folder = vault / layout.SYSTEM / FOLDER
        leftover = folder / f".{change1.id}.tmp"
        leftover.write_text("junk")

        change2 = _make_change(state="done")
        save(vault, change2)

        # List every file including hidden ones
        all_files = list(folder.iterdir())
        assert len(all_files) == 1
        assert all_files[0].name == f"{change1.id}.json"

        with open(all_files[0]) as f:
            obj = json.loads(f.read())
        assert obj["state"] == "done"

    def test_save_same_id_os_replace_fails_preserves_earlier(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Saving the same id again with os.replace failing keeps the earlier record's text."""
        vault = _build_vault(tmp_path)

        change1 = _make_change()
        save(vault, change1)

        def failing_replace(*args, **kwargs):
            raise OSError("replace error")

        monkeypatch.setattr(os, "replace", failing_replace)

        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change1)

        folder = vault / layout.SYSTEM / FOLDER
        tmp_files = list(folder.glob(".*.tmp"))
        assert len(tmp_files) == 0
        existing = folder / f"{change1.id}.json"
        assert existing.exists()

    def test_os_write_partial_stores_whole_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.write that writes at most 100 bytes per call still stores the whole record."""
        vault = _build_vault(tmp_path)
        change = _make_change()

        original_write = os.write

        def limited_write(fd: int, data: bytes) -> int:
            return original_write(fd, data[:100])

        monkeypatch.setattr(os, "write", limited_write)

        save(vault, change)

        filepath = vault / layout.SYSTEM / FOLDER / f"{change.id}.json"
        with open(filepath) as f:
            obj = json.loads(f.read())
        assert obj["id"] == change.id
        assert obj["state"] == change.state

    def test_no_system_folder_gives_fixed_sentence(self, tmp_path: Path) -> None:
        """No _system folder gives the fixed sentence."""
        vault = tmp_path / "vault"
        vault.mkdir()
        # Do not create _system at all

        change = _make_change()
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            save(vault, change)

    def test_path_traversal_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when path traversal is refused."""
        vault = _build_vault(tmp_path)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            try:
                read_note(vault, DataClass.PUBLIC, "../x.md")
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_symlink_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when a symlink note is refused."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "real.md"
        target.write_text("real")
        link = notes_dir / "link.md"
        link.symlink_to(target)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            try:
                read_note(vault, DataClass.PUBLIC, "notes/link.md")
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_hard_link_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when a hard-linked note is refused."""
        vault = _build_vault(tmp_path)
        notes_dir = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes"
        target = notes_dir / "hard_real.md"
        target.write_bytes(b"hard link")
        link = notes_dir / "hard.md"
        os.link(target, link)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            try:
                read_note(vault, DataClass.PUBLIC, "notes/hard.md")
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_over_limit_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when a note exceeds the byte limit."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/long.md"
        data = b"x" * (notes.MAX_NOTE_BYTES + 1)
        _write_note_raw(vault, cls, rel, data)
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            try:
                read_note(vault, cls, rel)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_non_utf8_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when bytes are not UTF-8."""
        vault = _build_vault(tmp_path)
        cls = DataClass.PUBLIC
        rel = "notes/bad.md"
        _write_note_raw(vault, cls, rel, b"\xff\xfe")
        with pytest.raises(ValueError, match=r"That note can't be changed here."):
            try:
                read_note(vault, cls, rel)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_no_system_folder_cause_none(self, tmp_path: Path) -> None:
        """__cause__ is None when _system folder is missing."""
        vault = tmp_path / "vault"
        vault.mkdir()
        change = _make_change()
        with pytest.raises(
            ValueError, match=r"The change couldn't be recorded, so nothing was changed."
        ):
            try:
                save(vault, change)
            except ValueError as exc:
                assert exc.__cause__ is None
                raise

    def test_os_replace_fails_cause_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """__cause__ is None when os.replace raises OSError."""
        import tempfile

        def failing_replace(*args, **kwargs):
            raise OSError("replace error")

        monkeypatch.setattr(os, "replace", failing_replace)
        with tempfile.TemporaryDirectory() as td:
            v3 = Path(td) / "vault"
            v3.mkdir()
            system = v3 / layout.SYSTEM
            system.mkdir()
            for c in DataClass:
                class_dir = v3 / layout.CLASS_DIRS[c]
                class_dir.mkdir()
                for sub in layout.SUBDIRS[c]:
                    (class_dir / sub).mkdir()
            change = _make_change()
            with pytest.raises(
                ValueError, match=r"The change couldn't be recorded, so nothing was changed."
            ):
                try:
                    save(v3, change)
                except ValueError as exc:
                    assert exc.__cause__ is None
                    raise
