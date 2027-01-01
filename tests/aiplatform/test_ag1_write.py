"""Tests for suggestions.save: atomic write, error handling, and partial write recovery."""

import json
import os
from dataclasses import replace as dataclasses_replace
from pathlib import Path

import pytest

import aiplatform.aivault.suggestions as s
from aiplatform.aivault.changes import Edit
from aiplatform.aivault.suggestions import Suggestion, SuggestionError
from aiplatform.tool_server.identity import DataClass

SUG_ID = "sug-20250102-030405-abcdef"
AT = "2025-01-02T03:04:05+00:00"
REL = "notes/a.md"
DIGEST = "a" * 64


def _make_suggestion(title: str = "Edit note") -> Suggestion:
    """Return a synthetic suggestion with the required id and defaults."""
    return Suggestion(
        id=SUG_ID,
        at=AT,
        cls=DataClass.INTERNAL,
        kind="note.edit",
        rel=REL,
        digest=DIGEST,
        title=title,
        did="Edited note",
        why="One correction",
        edits=(Edit(rel=REL, before="old", after="new"),),
    )


def _record_path(root: Path, suggestion: Suggestion) -> Path:
    """Return the expected file path for *suggestion* under *root*."""
    return root / "_system" / s.FOLDER / (suggestion.id + ".json")


@pytest.fixture()
def vault(tmp_path: Path) -> Path:
    """Return a vault root with ``_system`` created at mode 0o700."""
    system = tmp_path / "_system"
    system.mkdir(mode=0o700)
    return tmp_path


class TestSaveOSErrorOnReplace:
    """When os.replace fails, the original file must stay unchanged."""

    def test_os_replace_raises_keeps_original(
        self, vault: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.replace failure must leave the old file bytes and name untouched."""
        suggestion = _make_suggestion()
        root = vault

        # First, save a good suggestion and record its bytes.
        s.save(root, suggestion)
        record_path = _record_path(root, suggestion)
        old_bytes = record_path.read_bytes()
        old_name = record_path.name

        # Patch os.replace inside a monkeypatch.context around s.save.
        def raise_osreplace(*_args: object, **_kwargs: object) -> None:
            raise OSError("synthetic-private-text")

        with pytest.raises(SuggestionError) as exc_info, monkeypatch.context() as mp:
            mp.setattr("os.replace", raise_osreplace)
            suggestion2 = dataclasses_replace(suggestion, title="New title")
            s.save(root, suggestion2)

        err = exc_info.value
        assert str(err) == "The suggestion couldn't be saved."
        assert err.__cause__ is None
        assert err.__suppress_context__ is True

        # The original file must be unchanged.
        assert record_path.exists()
        assert record_path.read_bytes() == old_bytes
        assert record_path.name == old_name


class TestSaveOSErrorOnFsync:
    """When os.fsync fails on the temp fd, the original file must stay unchanged."""

    def test_os_fsync_raises_keeps_original(
        self, vault: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.fsync failure on the temp fd must leave the old file untouched."""
        suggestion = _make_suggestion()
        root = vault

        s.save(root, suggestion)
        record_path = _record_path(root, suggestion)
        old_bytes = record_path.read_bytes()

        # Patch os.fsync to raise for the temporary fd only.
        def raise_osfsync(*_args: object, **_kwargs: object) -> None:
            raise OSError("synthetic-fsync")

        with pytest.raises(SuggestionError) as exc_info, monkeypatch.context() as mp:
            mp.setattr("os.fsync", raise_osfsync)
            suggestion2 = dataclasses_replace(suggestion, title="Fsync fail")
            s.save(root, suggestion2)

        err = exc_info.value
        assert str(err) == "The suggestion couldn't be saved."
        assert err.__cause__ is None
        assert err.__suppress_context__ is True

        assert record_path.exists()
        assert record_path.read_bytes() == old_bytes


class TestSaveOsWriteReturnsZero:
    """When os.write returns 0 on the first write, the save must fail loudly."""

    def test_os_write_returns_zero_fails(
        self, vault: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """os.write returning 0 on first write must raise SuggestionError."""
        suggestion = _make_suggestion()
        root = vault

        s.save(root, suggestion)
        record_path = _record_path(root, suggestion)
        old_bytes = record_path.read_bytes()

        original_write = os.write
        write_count = 0

        def counting_write(fd: int, data: bytes) -> int:
            nonlocal write_count
            write_count += 1
            if write_count == 1:
                return 0
            return original_write(fd, data)

        with pytest.raises(SuggestionError) as exc_info, monkeypatch.context() as mp:
            mp.setattr("os.write", counting_write)
            suggestion2 = dataclasses_replace(suggestion, title="Write zero")
            s.save(root, suggestion2)

        err = exc_info.value
        assert str(err) == "The suggestion couldn't be saved."

        assert record_path.exists()
        assert record_path.read_bytes() == old_bytes


class TestOsWritePartialDelegation:
    """When os.write delegates only the first 3 bytes, the save should succeed."""

    def test_os_write_partial_succeeds(self, vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """os.write delegating only first 3 bytes must still succeed."""
        suggestion = _make_suggestion()
        root = vault

        original_write = os.write

        def partial_write(fd: int, data: bytes) -> int:
            return original_write(fd, data[:3])

        with monkeypatch.context() as mp:
            mp.setattr("os.write", partial_write)
            s.save(root, suggestion)

        record_path = _record_path(root, suggestion)
        assert record_path.exists()
        data = json.loads(record_path.read_bytes())
        assert data["id"] == SUG_ID
        assert data["title"] == "Edit note"


def test_a_failed_save_leaves_no_temporary_file(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The note's text doesn't stay behind in a hidden file."""

    def broken(*_args: object, **_kwargs: object) -> None:
        raise OSError("synthetic")

    monkeypatch.setattr("os.replace", broken)
    with pytest.raises(SuggestionError):
        s.save(vault, _make_suggestion())
    assert list((vault / "_system" / s.FOLDER).iterdir()) == []


def test_a_link_in_place_of_the_temporary_file(vault: Path) -> None:
    """Something else under the temporary name is neither followed nor removed."""
    s.save(vault, _make_suggestion())
    outside = vault / "outside.txt"
    outside.write_text("mine")
    link = vault / "_system" / s.FOLDER / f".{SUG_ID}.tmp"
    link.symlink_to(outside)
    with pytest.raises(SuggestionError):
        s.save(vault, _make_suggestion("New title"))
    assert link.is_symlink()
    assert outside.read_text() == "mine"
    assert s.load(vault, SUG_ID).title == "Edit note"


def test_a_file_left_by_a_crash_is_replaced(vault: Path) -> None:
    """A temporary file of an earlier, cut-off save doesn't block the next one."""
    s.save(vault, _make_suggestion())
    (vault / "_system" / s.FOLDER / f".{SUG_ID}.tmp").write_text("half")
    s.save(vault, _make_suggestion("New title"))
    assert s.load(vault, SUG_ID).title == "New title"
    assert len(list((vault / "_system" / s.FOLDER).iterdir())) == 1


def test_size_limit(vault: Path) -> None:
    """A record of exactly the limit is kept; one byte more is not saved and not read."""
    item = _make_suggestion()
    s.save(vault, item)
    path = _record_path(vault, item)
    room = s.MAX_RECORD_BYTES - path.stat().st_size
    full = dataclasses_replace(item, edits=(Edit(REL, "old", "new" + "x" * room),))
    s.save(vault, full)
    assert path.stat().st_size == s.MAX_RECORD_BYTES
    assert s.load(vault, SUG_ID) == full
    over = dataclasses_replace(item, edits=(Edit(REL, "old", "new" + "x" * (room + 1)),))
    with pytest.raises(SuggestionError, match=r"^The suggestion couldn't be saved\.$"):
        s.save(vault, over)
    assert s.load(vault, SUG_ID) == full
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(SuggestionError, match=r"^That suggestion can't be read\.$"):
        s.load(vault, SUG_ID)
