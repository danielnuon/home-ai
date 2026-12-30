"""Tests for commit rejecting invalid inputs and recording a successful note change."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

import aiplatform.aivault.changes as journal
from aiplatform.aivault.changes import Change, ChangeError, Edit
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _changes_dir(vault: Path) -> Path:
    """Return the _system/changes folder path."""
    return vault / "_system" / "changes"


def test_commit_rejects_plain_list_of_edits(tmp_path: Path) -> None:
    """Commit rejects a plain list of valid Edits instead of a tuple."""
    vault = _build_vault(tmp_path)
    edit = Edit(rel="notes/a.md", before=None, after="hello")
    with pytest.raises(ChangeError):
        journal.commit(
            vault,
            DataClass.INTERNAL,
            [edit],
            actor="owner",
            kind="note",
            now=datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC),
        )
    assert not _changes_dir(vault).exists() or not list(_changes_dir(vault).iterdir())


def test_commit_rejects_none_datetime(tmp_path: Path) -> None:
    """Commit rejects None in place of an aware datetime."""
    vault = _build_vault(tmp_path)
    edit = Edit(rel="notes/a.md", before=None, after="hello")
    with pytest.raises(ChangeError):
        journal.commit(
            vault,
            DataClass.INTERNAL,
            (edit,),
            actor="owner",
            kind="note",
            now=None,
        )
    assert not _changes_dir(vault).exists() or not list(_changes_dir(vault).iterdir())


def test_commit_rejects_naive_datetime(tmp_path: Path) -> None:
    """Commit rejects a naive datetime."""
    vault = _build_vault(tmp_path)
    edit = Edit(rel="notes/a.md", before=None, after="hello")
    with pytest.raises(ChangeError):
        journal.commit(
            vault,
            DataClass.INTERNAL,
            (edit,),
            actor="owner",
            kind="note",
            now=datetime(2025, 1, 1, 0, 0, 0),
        )
    assert not _changes_dir(vault).exists() or not list(_changes_dir(vault).iterdir())


def test_commit_successful_note_year_999(tmp_path: Path) -> None:
    """A successful new note using year 999 on January 2 at 03:04:05 UTC."""
    vault = _build_vault(tmp_path)
    edit = Edit(rel="notes/a.md", before=None, after="content")
    now = datetime(999, 1, 2, 3, 4, 5, tzinfo=UTC)
    result = journal.commit(
        vault,
        DataClass.INTERNAL,
        (edit,),
        actor="owner",
        kind="note",
        now=now,
    )
    assert re.fullmatch(r"chg-09990102-030405-[0-9a-f]{6}", result.id)
    loaded = journal.load(vault, result.id)
    assert loaded.id == result.id
    assert loaded.at == result.at
    assert loaded.actor == result.actor
    assert loaded.kind == result.kind
    assert loaded.cls == result.cls
    assert loaded.edits == result.edits
    assert loaded.action == result.action
    assert loaded.undoes == result.undoes
    assert loaded.state == result.state
    record_path = _changes_dir(vault) / f"{result.id}.json"
    raw = record_path.read_bytes()
    expected = json.dumps(_record_for_test(result)).encode("utf-8")
    assert raw == expected


def _record_for_test(change: Change) -> dict:
    """Build the JSON-serialisable dict matching journal._record."""
    edits_list = [{"rel": e.rel, "before": e.before, "after": e.after} for e in change.edits]
    return {
        "version": journal.VERSION,
        "id": change.id,
        "at": change.at,
        "actor": change.actor,
        "kind": change.kind,
        "cls": change.cls.name.lower(),
        "edits": edits_list,
        "action": change.action,
        "undoes": change.undoes,
        "state": change.state,
    }
