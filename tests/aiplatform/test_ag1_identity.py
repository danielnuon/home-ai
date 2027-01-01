"""Tests for suggestion identity: save, load, and every agree on each suggestion."""

from pathlib import Path

import pytest

import aiplatform.aivault.suggestions as s
from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass

_VALID_ID_1 = "sug-20250102-030405-abcdef"
_VALID_ID_2 = "sug-20250103-040506-fedcba"


def _make_suggestion() -> s.Suggestion:
    """Return a synthetic suggestion with the required fields."""
    return s.Suggestion(
        id=_VALID_ID_1,
        at="2025-01-02T03:04:05+00:00",
        cls=DataClass.INTERNAL,
        kind="note.edit",
        rel="notes/a.md",
        digest="a" * 64,
        title="Edit note",
        did="Edited note",
        why="One correction",
        edits=(Edit("notes/a.md", "old", "new"),),
    )


def _system_dir(root: Path) -> Path:
    """Return the _system directory inside the vault root."""
    return root / "_system"


def _suggestions_dir(root: Path) -> Path:
    """Return the suggestions folder inside _system."""
    return _system_dir(root) / s.FOLDER


def test_save_load_every_agree(tmp_path: Path) -> None:
    """Save a suggestion and verify load and every return it."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    loaded = s.load(vault, _VALID_ID_1)
    assert loaded.id == item.id
    assert loaded.at == item.at
    assert loaded.cls == item.cls
    assert loaded.kind == item.kind
    assert loaded.rel == item.rel
    assert loaded.digest == item.digest
    assert loaded.title == item.title
    assert loaded.did == item.did
    assert loaded.why == item.why
    assert loaded.edits == item.edits
    assert loaded.state == item.state
    assert loaded.moved == item.moved
    assert loaded.approval == item.approval
    assert loaded.change == item.change
    assert loaded.problem == item.problem
    every_list = s.every(vault)
    assert len(every_list) == 1
    assert every_list[0].id == item.id


def test_file_mode_and_folder_mode(tmp_path: Path) -> None:
    """The suggestion file has mode 0600 inside a folder with mode 0700."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    suggestions_dir = _suggestions_dir(vault)
    assert suggestions_dir.stat().st_mode & 0o777 == 0o700
    file_path = suggestions_dir / f"{_VALID_ID_1}.json"
    assert file_path.exists()
    assert file_path.stat().st_mode & 0o777 == 0o600


def test_no_root_suggestions_folder(tmp_path: Path) -> None:
    """There is no suggestions folder directly at the vault root."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    assert not (vault / s.FOLDER).exists()


def test_copy_with_valid_id_load_fails(tmp_path: Path) -> None:
    """Copy the file under a distinct valid id; load with that id raises SuggestionError."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    suggestions_dir = _suggestions_dir(vault)
    src = suggestions_dir / f"{_VALID_ID_1}.json"
    dst = suggestions_dir / f"{_VALID_ID_2}.json"
    dst.write_text(src.read_text())
    with pytest.raises(s.SuggestionError, match=r"That suggestion can't be read."):
        s.load(vault, _VALID_ID_2)


def test_copy_with_valid_id_every_returns_one(tmp_path: Path) -> None:
    """After copying under a valid id, every returns exactly the original item."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    suggestions_dir = _suggestions_dir(vault)
    src = suggestions_dir / f"{_VALID_ID_1}.json"
    dst = suggestions_dir / f"{_VALID_ID_2}.json"
    dst.write_text(src.read_text())
    every_list = s.every(vault)
    assert len(every_list) == 1
    assert every_list[0].id == _VALID_ID_1


def test_malformed_json_every_returns_one(tmp_path: Path) -> None:
    """Replace the copy with malformed JSON; every still returns exactly the original."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    suggestions_dir = _suggestions_dir(vault)
    dst = suggestions_dir / f"{_VALID_ID_2}.json"
    dst.write_text("{invalid json}")
    every_list = s.every(vault)
    assert len(every_list) == 1
    assert every_list[0].id == _VALID_ID_1


def test_original_loads_after_malformed_copy(tmp_path: Path) -> None:
    """The original suggestion still loads after a malformed copy exists."""
    vault = tmp_path
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    item = _make_suggestion()
    s.save(vault, item)
    suggestions_dir = _suggestions_dir(vault)
    dst = suggestions_dir / f"{_VALID_ID_2}.json"
    dst.write_text("{invalid json}")
    loaded = s.load(vault, _VALID_ID_1)
    assert loaded.id == _VALID_ID_1


def test_symlink_in_place_of_system_save_fails(tmp_path: Path) -> None:
    """Place a symlink in place of _system; save fails with SuggestionError."""
    vault = tmp_path
    other = tmp_path / "other"
    other.mkdir(mode=0o700)
    _system = _system_dir(vault)
    _system.mkdir(mode=0o700)
    _system.rmdir()
    _system.symlink_to(other)
    item = _make_suggestion()
    with pytest.raises(s.SuggestionError, match=r"The suggestion couldn't be saved."):
        s.save(vault, item)
    assert not (other / s.FOLDER).exists()
    assert not (vault / s.FOLDER).exists()
