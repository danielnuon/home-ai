"""Taking a change back (uc3) and removing its record: never over an edit made later."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault import changes
from aiplatform.aivault.changes import Change, ChangeConflictError, ChangeError, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
INTERNAL = DataClass.INTERNAL
UNKNOWN = "That change isn't recorded."
MOVE = (Edit("notes/a.md", "a\r\n", None), Edit("areas/a.md", None, "a\r\n"))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A vault with its folders and one note in each class."""
    root = tmp_path / "vault"
    (root / "_system").mkdir(parents=True)
    for cls, folders in layout.SUBDIRS.items():
        for folder in folders:
            (root / layout.CLASS_DIRS[cls] / folder).mkdir(parents=True)
        (root / layout.CLASS_DIRS[cls] / "notes/a.md").write_bytes(b"a\r\n")
    return root


def _commit(root: Path, *edits: Edit, **fields: Any) -> Change:
    """Commit a change by Atlas."""
    known: dict[str, Any] = {"actor": "atlas", "kind": "edit", "now": NOW}
    return changes.commit(root, fields.pop("cls", INTERNAL), edits, **(known | fields))


def _undo(root: Path, change: Change) -> Change:
    """The Owner takes a change back."""
    return changes.undo(root, change.id, actor="owner", now=NOW)


def _notes(root: Path, cls: str = "internal") -> dict[str, bytes]:
    """Every file of one class."""
    folder = root / cls
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def _state(root: Path, change: Change) -> str:
    """What the record says now."""
    return changes.load(root, change.id).state


@pytest.mark.parametrize(
    "edits",
    [
        (Edit("notes/new.md", None, "n"),),
        (Edit("notes/a.md", "a\r\n", "b"),),
        (Edit("notes/a.md", "a\r\n", None),),
        MOVE,
    ],
)
@pytest.mark.parametrize("cls", list(DataClass))
def test_the_notes_are_back(root: Path, cls: DataClass, edits: tuple[Edit, ...]) -> None:
    """To the byte, in the change's own class."""
    everything = {name: _notes(root, name) for name in layout.CLASS_DIRS.values()}
    change = _commit(root, *edits, cls=cls)
    back = _undo(root, change)
    assert {name: _notes(root, name) for name in layout.CLASS_DIRS.values()} == everything
    assert (back.kind, back.undoes, back.state) == ("undo", change.id, "done")
    assert (back.actor, back.cls) == ("owner", cls)
    assert changes.load(root, back.id) == back
    assert _state(root, change) == "undone"


def test_only_once(root: Path) -> None:
    """The second time says so."""
    change = _commit(root, *MOVE)
    _undo(root, change)
    with pytest.raises(ChangeError) as caught:
        _undo(root, change)
    assert str(caught.value) == "That change was already undone."


def test_undo_the_undo(root: Path) -> None:
    """The later text is back, and the first change can be undone again."""
    change = _commit(root, Edit("notes/a.md", "a\r\n", "b"))
    back = _undo(root, change)
    _undo(root, back)
    assert _notes(root) == {"notes/a.md": b"b"}
    assert (_state(root, change), _state(root, back)) == ("done", "undone")
    _undo(root, change)
    assert _notes(root) == {"notes/a.md": b"a\r\n"}


def test_a_hand_edit_stays(root: Path) -> None:
    """A note edited after the change is not touched."""
    change = _commit(root, *MOVE)
    (root / "internal/areas/a.md").write_text("by hand")
    with pytest.raises(ChangeConflictError):
        _undo(root, change)
    assert _notes(root) == {"areas/a.md": b"by hand"}
    assert _state(root, change) == "done"


def test_a_capture_that_was_filed(root: Path) -> None:
    """The filing has to be undone first."""
    capture = _commit(root, Edit("captures/c.md", None, "c"))
    filing = _commit(root, Edit("notes/c.md", None, "c"), Edit("captures/c.md", "c", None))
    with pytest.raises(ChangeConflictError):
        _undo(root, capture)
    _undo(root, filing)
    _undo(root, capture)
    assert _notes(root) == {"notes/a.md": b"a\r\n"}


def test_the_old_name_is_taken(root: Path) -> None:
    """A move is not undone over another note."""
    change = _commit(root, *MOVE)
    (root / "internal/notes/a.md").write_text("another")
    before = _notes(root)
    with pytest.raises(ChangeConflictError):
        _undo(root, change)
    assert _notes(root) == before


def _started(root: Path) -> Change:
    """The record of a move that stopped before its first edit."""
    change = Change("chg-20260101-000000-abcdef", NOW.isoformat(), "atlas", "file", INTERNAL, MOVE)
    changes.save(root, change)
    return change


def test_a_move_that_stopped_halfway(root: Path) -> None:
    """Only the edit that was made is taken back."""
    change = _started(root)
    (root / "internal/areas/a.md").write_bytes(b"a\r\n")
    back = _undo(root, change)
    assert _notes(root) == {"notes/a.md": b"a\r\n"}
    assert back.edits == (Edit("areas/a.md", "a\r\n", None),)
    assert _state(root, change) == "undone"


@pytest.mark.parametrize("text", ["", "a"])
def test_a_new_note_that_was_cut_off(root: Path, text: str) -> None:
    """A crash while it was written doesn't stop the undo; its undo tells it's half made."""
    change = _started(root)
    (root / "internal/areas/a.md").write_text(text)
    back = _undo(root, change)
    assert _notes(root) == {"notes/a.md": b"a\r\n"}
    _undo(root, back)
    assert _notes(root) == {"notes/a.md": b"a\r\n", "areas/a.md": text.encode()}
    assert _state(root, change) == "started"


def test_a_started_change_with_another_text(root: Path) -> None:
    """Text that is no part of the note is somebody's own."""
    change = _started(root)
    (root / "internal/areas/a.md").write_text("by hand")
    with pytest.raises(ChangeConflictError):
        _undo(root, change)
    assert _notes(root)["areas/a.md"] == b"by hand"


def test_the_hidden_file_of_a_crash_goes(root: Path) -> None:
    """It holds note text, and only this change's own file is removed."""
    edits = (
        Edit("notes/a.md", "a\r\n", "b"),
        Edit("notes/lost/x.md", "x", "y"),
        Edit("areas/n.md", None, "n"),
    )
    change = Change("chg-20260101-000000-abcdef", NOW.isoformat(), "atlas", "edit", INTERNAL, edits)
    changes.save(root, change)
    (root / f"internal/notes/.{change.id}.tmp").write_text("b")
    (root / "internal/notes/.other.tmp").write_text("o")
    with pytest.raises(ChangeConflictError):  # The second note is gone, by somebody else's hand.
        _undo(root, change)
    assert _notes(root) == {"notes/a.md": b"a\r\n", "notes/.other.tmp": b"o"}


def test_a_started_replacement_is_not_cut(root: Path) -> None:
    """A replaced note is never cut off, so a shorter text there is the Owner's."""
    edits = (Edit("notes/a.md", "old", "a\r\nmore"),)
    change = Change("chg-20260101-000000-abcdef", NOW.isoformat(), "atlas", "edit", INTERNAL, edits)
    changes.save(root, change)
    with pytest.raises(ChangeConflictError):
        _undo(root, change)


def test_a_change_that_never_began(root: Path) -> None:
    """Nothing to do, so no second record."""
    change = _started(root)
    assert _undo(root, change).id == change.id
    assert [(c.id, c.state) for c in changes.recent(root, [INTERNAL])] == [(change.id, "undone")]


@pytest.mark.parametrize("change_id", ["../x", "chg-20260101-000009-abcdef"])
def test_unknown_ids(root: Path, change_id: str) -> None:
    """The same sentence from both functions."""
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.undo(root, change_id, actor="owner", now=NOW)
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.forget(root, change_id)


@pytest.mark.parametrize("change_id", [None, 5])
def test_ids_that_are_no_text(root: Path, change_id: Any) -> None:
    """The service passes on what it was sent."""
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.forget(root, change_id)


def test_nobody_else_can_undo(root: Path) -> None:
    """Also when there is nothing left to take back."""
    with pytest.raises(ChangeError, match="isn't valid"):
        changes.undo(root, _started(root).id, actor="nobody", now=NOW)


def test_the_first_change_was_forgotten(root: Path) -> None:
    """Undoing its undo still works."""
    change = _commit(root, Edit("notes/a.md", "a\r\n", "b"))
    back = _undo(root, change)
    changes.forget(root, change.id)
    _undo(root, back)
    assert _notes(root) == {"notes/a.md": b"b"}


@pytest.mark.parametrize("broken", [False, True])
def test_forget(root: Path, broken: bool) -> None:
    """The record goes, also a broken one; the notes stay."""
    change = _commit(root, *MOVE)
    path = root / "_system/changes" / f"{change.id}.json"
    if broken:
        path.write_text("{")
    changes.forget(root, change.id)
    assert not path.exists()
    assert _notes(root) == {"areas/a.md": b"a\r\n"}
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.load(root, change.id)


def test_forget_waits_for_an_undo(root: Path) -> None:
    """A record is not removed while a change is being made."""
    change = _commit(root, *MOVE)
    with ThreadPoolExecutor(1) as pool:
        with changes._lock:
            going = pool.submit(changes.forget, root, change.id)
            with pytest.raises(TimeoutError):
                going.result(timeout=0.2)
            assert _state(root, change) == "done"
        going.result(timeout=5)


def test_forget_only_removes_records(root: Path, tmp_path: Path) -> None:
    """A link or a folder with a record's name is no record."""
    change = _commit(root, *MOVE)
    path = root / "_system/changes" / f"{change.id}.json"
    target = path.rename(tmp_path / "target.json")
    path.symlink_to(target)
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.forget(root, change.id)
    assert target.exists() and path.is_symlink()
    path.unlink()
    path.hardlink_to(target)
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.forget(root, change.id)
    path.unlink()
    path.mkdir()
    with pytest.raises(ChangeError, match=UNKNOWN):
        changes.forget(root, change.id)


def test_forget_on_a_bad_disk(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fixed sentence that hides the path."""
    change = _commit(root, *MOVE)

    def fail(*_: object, **__: object) -> None:
        raise OSError("disk")

    monkeypatch.setattr(os, "unlink", fail)
    with pytest.raises(ChangeError) as caught:
        changes.forget(root, change.id)
    assert str(caught.value) == "The record couldn't be removed."
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_a_record_that_cannot_be_written_after_the_undo(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The notes are back, so it isn't reported as a failure."""
    change = _commit(root, *MOVE)
    save = changes.save

    def fail_undone(where: Path, record: Change) -> None:
        if record.state == "undone":
            raise ChangeError("no")
        save(where, record)

    monkeypatch.setattr(changes, "save", fail_undone)
    assert _undo(root, change).state == "done"
    assert _notes(root) == {"notes/a.md": b"a\r\n"}
