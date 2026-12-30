"""Synthetic contract tests for load rejecting unreadable vault journal files."""

import json
import os
from pathlib import Path

import pytest

from aiplatform.aivault.changes import ChangeError, Edit, load, save
from tests.aiplatform.test_uc1a_read_and_save import _build_vault, _make_change


def test_broken_json_curly_brace(tmp_path: Path) -> None:
    """Broken JSON '{' is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    filepath.write_text("{", encoding="utf-8")
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_invalid_utf8_bytes(tmp_path: Path) -> None:
    """Invalid UTF-8 via bytes([255]) is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    filepath.write_bytes(bytes([255]))
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_deeply_nested_array(tmp_path: Path) -> None:
    """Deeply nested array (2500 brackets) is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    filepath.write_text("[" * 2500, encoding="utf-8")
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_directory_at_record_path(tmp_path: Path) -> None:
    """A directory at the record path is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    filepath.unlink()
    folder.mkdir(exist_ok=True)
    target = folder / f"{change.id}.json"
    target.mkdir()
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_symlink_at_record_path(tmp_path: Path) -> None:
    """A symlink at the record path is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    target = tmp_path / "target.json"
    filepath = folder / f"{change.id}.json"
    filepath.rename(target)
    filepath.symlink_to(target)
    decoded = json.loads(target.read_text(encoding="utf-8"))
    assert decoded["id"] == change.id
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_hard_link(tmp_path: Path) -> None:
    """A hard link (both names remain) is rejected with the fixed sentence."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    hardlink = folder / f"{change.id}.hardlink.json"
    os.link(filepath, hardlink)
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_duplicate_top_level_keys(tmp_path: Path) -> None:
    """Duplicate top-level key 'state' before a valid field is rejected."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    folder = vault / "_system" / "changes"
    filepath = folder / f"{change.id}.json"
    raw = filepath.read_text(encoding="utf-8")
    assert raw.startswith("{")
    fixed = '{"state":"done",' + raw[1:]
    assert json.loads(fixed) == json.loads(raw)
    assert fixed.count('"state"') == 2
    filepath.write_text(fixed, encoding="utf-8")
    with pytest.raises(ChangeError, match=r"That change's record can't be read."):
        load(vault, change.id)


def test_positive_control_untouched_file(tmp_path: Path) -> None:
    """Positive control on the untouched single-link regular file."""
    vault = _build_vault(tmp_path)
    change = _make_change(
        edits=(Edit(rel="notes/a.md", before=None, after="hello"),),
    )
    save(vault, change)
    result = load(vault, change.id)
    assert result.id == change.id
