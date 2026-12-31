"""Copies a stopped move left behind are moved out of the way, and nothing else is (mg4c)."""

import io
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, migration_write
from aiplatform.vault.migrate import MigrationError


def _entry(row_id: str, body: str = "Text.") -> migration_write.Entry:
    """One made-up case as the move renders it."""
    text = f"---\ntype: note\n---\n\n# A\n\n{body}\n\nMigrated from personal.db cases {row_id}."
    return ("cases", row_id, f"notes/cases/a-{row_id}.md", text)


@pytest.fixture(autouse=True)
def _keep_umask() -> Iterator[None]:
    """The child sets the process's umask; put it back, or later tests write with the wrong mode."""
    before = os.umask(0o022)
    yield
    os.umask(before)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """An empty vault."""
    for cls in DataClass:
        for sub in layout.SUBDIRS[cls]:
            (layout.class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    return tmp_path


def _names(root: Path) -> list[str]:
    """Every file in the internal class."""
    top = root / "internal"
    return sorted(str(p.relative_to(top)) for p in top.rglob("*") if not p.is_dir())


def test_only_copies_outside_the_batch_are_moved(root: Path) -> None:
    """The bytes stay the same, and a second look finds nothing more."""
    first = [_entry("c1"), _entry("c2"), _entry("c3")]
    migration_write.write_notes(root, first)
    now = [_entry("c1"), _entry("c3", "Edited.")]
    assert migration_write.set_aside(root, now) == 2
    assert (root / "internal" / first[0][2]).read_text() == first[0][3]
    aside = [name for name in _names(root) if name.startswith("stopped-move-")]
    assert [name.split("/", 1)[1] for name in aside] == ["cases/a-c2.md", "cases/a-c3.md"]
    assert (root / "internal" / aside[0]).read_text() == first[1][3]
    assert migration_write.set_aside(root, now) == 0
    assert migration_write.write_notes(root, now)["cases"] == 2


def test_the_owners_own_notes_stay(root: Path) -> None:
    """No mark, a mark inside a sentence, another table's mark, another folder, and a link."""
    folder = root / "internal" / "notes" / "cases"
    folder.mkdir()
    mark = "Migrated from personal.db cases c9."
    (folder / "plain.md").write_text("My own note.\n")
    (folder / "quote.md").write_text(f"It says: {mark}\n")
    (folder / "other.md").write_text("Migrated from personal.db leads l1.\n")
    (folder / "list.txt").write_text(mark)
    (root / "internal" / "notes" / "loose.md").write_text(mark)
    (folder / "link.md").symlink_to(root / "internal" / "notes" / "loose.md")
    before = _names(root)
    assert migration_write.set_aside(root, []) == 0
    assert _names(root) == before


def test_a_copy_the_owner_added_to_is_moved_whole(root: Path) -> None:
    """Text after the mark is kept with the rest."""
    migration_write.write_notes(root, [_entry("c1")])
    path = root / "internal" / _entry("c1")[2]
    path.write_bytes(path.read_bytes() + b"\r\nAdded by hand.\n")
    assert migration_write.set_aside(root, []) == 1
    (name,) = _names(root)
    assert (root / "internal" / name).read_bytes().endswith(b"Added by hand.\n")


def test_nothing_moves_for_a_bad_batch_or_a_linked_folder(root: Path, tmp_path: Path) -> None:
    """The refusal comes first."""
    migration_write.write_notes(root, [_entry("c1")])
    with pytest.raises(MigrationError):
        migration_write.set_aside(root, [("cases", "c2", "../out.md", "x")])
    (root / "internal" / "notes" / "leads").symlink_to(tmp_path)
    before = _names(root)
    with pytest.raises(MigrationError, match="leads"):
        migration_write.set_aside(root, [])
    assert _names(root) == before


def test_the_child_says_how_many_and_the_service_shows_none(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the child's own entry point, then the real indexer."""
    monkeypatch.setattr(migration_write.os, "geteuid", lambda: 501)
    migration_write.write_notes(root, [_entry("c1"), _entry("c2")])

    def child(**extra: object) -> tuple[int, dict[str, Any]]:
        asked = json.dumps({"root": str(root), "notes": [_entry("c1")]} | extra).encode()
        said = io.StringIO()
        return migration_write.main(io.BytesIO(asked), said), json.loads(said.getvalue())

    before = _names(root)
    for extra in ({}, {"set_aside": 1}, {"set_aside": True, "more": 1}):
        assert child(**extra) == (1, {"ok": False, "error": "Bad input."})
    refused = {"ok": False, "error": migration_write.OLD_COPIES, "old": 1}
    assert child(set_aside=False) == (1, refused)
    assert _names(root) == before

    code, answer = child(set_aside=True)
    assert code == 0
    assert (answer["ok"], answer["counts"]["cases"], answer["set_aside"]) == (True, 1, 1)

    service = VaultService(root, 466, 462)
    service.refresh()
    hits = service.handle(466, {"op": "brain.search", "query": "Text"})["hits"]
    assert [hit["rel"] for hit in hits] == ["notes/cases/a-c1.md"]
