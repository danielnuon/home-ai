"""Guard suggested_edits.build against the watch list and unreadable notes."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.aivault.suggested_edits import EditError
from aiplatform.aivault.suggested_edits import build as se_build
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir

# Keep the fixture visible to pytest
from tests.aiplatform.test_aivault_service import vault as _vault  # noqa: F401

NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def _snap(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            result[str(path.relative_to(root))] = path.read_bytes()
    return result


@pytest.mark.parametrize(
    "rel",
    [
        "notes/atlas-watch.md",
        "notes/Atlas-Watch.md",
        "drafts/x.md",
        "captures/x.md",
        "../x.md",
        "notes/x.txt",
    ],
)
def test_refused_paths(vault: VaultService, rel: str) -> None:
    """Watch paths, non-changeable folders, traversal and non-md are refused."""
    snap = _snap(vault.root)
    with pytest.raises(EditError) as exc:
        se_build(vault.root, DataClass.INTERNAL, "note.edit", rel, {"status": "waiting"}, now=NOW)
    assert str(exc.value) == "That isn't a note Atlas can change."
    assert _snap(vault.root) == snap


@pytest.mark.parametrize(
    "kind,values",
    [
        ("note.create", {"type": "task", "title": "X", "area": "home-yard"}),
        ("note.done", {}),
        ("note.file", {"type": "task", "area": "home-yard"}),
    ],
)
def test_refused_watch_as_source(vault: VaultService, kind: str, values: dict[str, str]) -> None:
    """Watch paths refused as source of note.create, note.done, note.file."""
    snap = _snap(vault.root)
    with pytest.raises(EditError) as exc:
        se_build(vault.root, DataClass.INTERNAL, kind, "notes/atlas-watch.md", values, now=NOW)
    assert str(exc.value) == "That isn't a note Atlas can change."
    assert _snap(vault.root) == snap


def test_missing_note(vault: VaultService) -> None:
    """A missing notes/path.md gets 'That note can't be read.'"""
    snap = _snap(vault.root)
    with pytest.raises(EditError) as exc:
        se_build(
            vault.root,
            DataClass.INTERNAL,
            "note.edit",
            "notes/path.md",
            {"status": "waiting"},
            now=NOW,
        )
    assert str(exc.value) == "That note can't be read."
    assert _snap(vault.root) == snap


def test_symlink_to_fixture_project(vault: VaultService) -> None:
    """An internal symlink to the fixture project gets 'That note can't be read.'"""
    notes_dir = class_dir(vault.root, DataClass.INTERNAL) / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    target = class_dir(vault.root, DataClass.INTERNAL) / "projects" / "roof.md"
    notes_dir.joinpath("link.md").symlink_to(target)
    snap = _snap(vault.root)
    with pytest.raises(EditError) as exc:
        se_build(
            vault.root,
            DataClass.INTERNAL,
            "note.edit",
            "notes/link.md",
            {"status": "waiting"},
            now=NOW,
        )
    assert str(exc.value) == "That note can't be read."
    assert _snap(vault.root) == snap


def test_non_utf8_note(vault: VaultService) -> None:
    """A note with non UTF-8 bytes gets 'That note can't be read.'"""
    notes_dir = class_dir(vault.root, DataClass.INTERNAL) / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    notes_dir.joinpath("bad.md").write_bytes(b"\xff\xfe")
    snap = _snap(vault.root)
    with pytest.raises(EditError) as exc:
        se_build(
            vault.root,
            DataClass.INTERNAL,
            "note.edit",
            "notes/bad.md",
            {"status": "waiting"},
            now=NOW,
        )
    assert str(exc.value) == "That note can't be read."
    assert _snap(vault.root) == snap
