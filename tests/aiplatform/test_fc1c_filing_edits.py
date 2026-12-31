"""Filing a capture: which two edits move it, and what can't be filed (fc1c)."""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.aivault import changes
from aiplatform.aivault.filing import FilingError, filed_text, filing_edits
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes

NOW = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
TEXT = "---\r\ntype: note\r\narea: home-yard\r\n---\r\n# Gutter\r\n\r\nIt leaks caf\u00e9.\r\n"
REL = "captures/2026-01-02-gutter-a1b2c3.md"
NAME = REL.split("/")[1]


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A vault with one capture."""
    for cls in DataClass:
        for sub in layout.SUBDIRS[cls]:
            (layout.class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    (tmp_path / "internal" / REL).write_bytes(TEXT.encode())
    return tmp_path


def _files(root: Path) -> dict[str, bytes]:
    """Every file outside ``_system``, with its bytes."""
    found = (p for p in root.rglob("*") if p.is_file() and "_system" not in p.parts)
    return {str(p.relative_to(root)): p.read_bytes() for p in found}


def _plan(
    root: Path, rel: str = REL, kind: str = "task", cls: DataClass = DataClass.INTERNAL
) -> tuple[changes.Edit, changes.Edit]:
    """File one capture into Home and yard, without a due date."""
    return filing_edits(root, cls, rel, kind, "home-yard", "")


def _refusal(root: Path, rel: str, cls: DataClass = DataClass.INTERNAL) -> str:
    """The sentence; nothing of the note or its path is in it or behind it."""
    with pytest.raises(FilingError) as caught:
        _plan(root, rel, cls=cls)
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    return str(caught.value)


@pytest.mark.parametrize(
    ("kind", "folder"), [("note", "notes"), ("task", "notes"), ("project", "projects")]
)
def test_the_plan_is_a_new_note_and_a_removed_capture(root: Path, kind: str, folder: str) -> None:
    """The name stays, the old text is exact, and nothing is written."""
    before = _files(root)
    new, old = _plan(root, kind=kind)
    assert new == changes.Edit(f"{folder}/{NAME}", None, filed_text(TEXT, kind, "home-yard", ""))
    assert old == changes.Edit(REL, TEXT, None)
    assert _files(root) == before


def test_area_and_due_reach_the_note(root: Path) -> None:
    """The Owner's choices are in the new text."""
    new, _ = filing_edits(root, DataClass.INTERNAL, REL, "task", "vehicles", "2026-02-01")
    assert new.after == filed_text(TEXT, "task", "vehicles", "2026-02-01")


def test_the_move_can_be_made_and_taken_back(root: Path) -> None:
    """Undo puts the capture back byte for byte."""
    before = _files(root)
    change = changes.commit(
        root, DataClass.INTERNAL, _plan(root), actor="owner", kind="file", now=NOW
    )
    assert set(_files(root)) == {f"internal/notes/{NAME}"}
    changes.undo(root, change.id, actor="owner", now=NOW)
    assert _files(root) == before


def test_it_never_replaces_a_note(root: Path) -> None:
    """Another note with that name stays, and so does the capture."""
    (root / "internal" / "notes" / NAME).write_text("Another note.\n")
    before = _files(root)
    with pytest.raises(changes.ChangeConflictError):
        changes.commit(root, DataClass.INTERNAL, _plan(root), actor="owner", kind="file", now=NOW)
    assert _files(root) == before


@pytest.mark.parametrize(
    "rel",
    [
        "notes/x.md",
        "drafts/x.md",
        "captures/sub/x.md",
        "captures/x.txt",
        "captures/.x.md",
        "captures",
        "",
        "../captures/x.md",
        "captures/../notes/x.md",
        "/captures/x.md",
        "captures/\ud800.md",
    ],
)
def test_only_a_capture_can_be_filed(root: Path, rel: str) -> None:
    """Every other or unsafe path gets the same sentence."""
    assert _refusal(root, rel) == "Only a quick note can be filed."


def test_nothing_public_is_a_capture(root: Path) -> None:
    """The public class has no captures folder."""
    assert "captures" not in layout.SUBDIRS[DataClass.PUBLIC]
    assert _refusal(root, REL, DataClass.PUBLIC) == "Only a quick note can be filed."


@pytest.mark.parametrize("case", ["link", "hard link", "not utf-8", "too long"])
def test_a_note_that_cannot_be_read(root: Path, case: str) -> None:
    """A link could lead anywhere; the rest can't be put back exactly."""
    path = root / "internal" / "captures" / "x.md"
    if case == "link":
        path.symlink_to(root / "internal" / REL)
    elif case == "hard link":
        os.link(root / "internal" / REL, path)
    else:
        path.write_bytes(b"\xff\xfe" if case == "not utf-8" else b"a" * (notes.MAX_NOTE_BYTES + 1))
    assert _refusal(root, "captures/x.md") == "That note can't be read."


def test_a_missing_capture(root: Path) -> None:
    """It may have been filed on another screen a moment ago."""
    with pytest.raises(FileNotFoundError) as caught:
        _plan(root, "captures/gone.md")
    assert "gone" not in str(caught.value)
