"""Tests for unique journal ids on random suffix collision."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault.changes import Edit, commit, load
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


def test_unique_journal_on_suffix_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retain both records when two commits collide on the random suffix."""
    vault = _build_vault(tmp_path)

    # Create the notes directory for the first note
    notes_dir = vault / "public" / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)

    # Track call count for the monkeypatch
    call_count = 0

    def fake_token_hex(n: int) -> str:
        """Return aaaaaa, aaaaaa, bbbbbb for n==3, real otherwise."""
        nonlocal call_count
        if n == 3:
            call_count += 1
            if call_count == 1:
                return "aaaaaa"
            if call_count == 2:
                return "aaaaaa"
            return "bbbbbb"
        return __import__("secrets").token_hex(n)

    monkeypatch.setattr("aiplatform.aivault.changes.secrets.token_hex", fake_token_hex)

    fixed_dt = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)

    edits1 = (
        Edit(
            rel="notes/first.md",
            before=None,
            after="First note content",
        ),
    )
    result1 = commit(
        vault,
        DataClass.PUBLIC,
        edits1,
        actor="owner",
        kind="note",
        now=fixed_dt,
    )

    edits2 = (
        Edit(
            rel="notes/second.md",
            before=None,
            after="Second note content",
        ),
    )
    result2 = commit(
        vault,
        DataClass.PUBLIC,
        edits2,
        actor="owner",
        kind="note",
        now=fixed_dt,
    )

    # The two records must have different ids
    assert result1.id != result2.id

    # Both ids must end with different hex suffixes
    id1_suffix = result1.id.split("-")[-1]
    id2_suffix = result2.id.split("-")[-1]
    assert id1_suffix == "aaaaaa"
    assert id2_suffix == "bbbbbb"

    # Both records must be loadable by their exact ids
    loaded1 = load(vault, result1.id)
    loaded2 = load(vault, result2.id)

    assert loaded1.id == result1.id
    assert loaded2.id == result2.id

    # Original notes must not have collided
    note1 = loaded1.edits[0].after
    note2 = loaded2.edits[0].after
    assert note1 == "First note content"
    assert note2 == "Second note content"
    assert note1 != note2

    # Both records must have same actor, kind, and datetime
    assert loaded1.actor == "owner"
    assert loaded2.actor == "owner"
    assert loaded1.kind == "note"
    assert loaded2.kind == "note"
    assert loaded1.at == "2025-01-01T12:00:00+00:00"
    assert loaded2.at == "2025-01-01T12:00:00+00:00"
