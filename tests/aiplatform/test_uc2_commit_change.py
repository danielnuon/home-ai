"""Making a recorded change (uc2): every edit or none, and never over somebody else's text."""

import fcntl
import os
import re
import stat
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault import changes
from aiplatform.aivault.changes import Change, ChangeConflictError, ChangeError, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
INTERNAL = DataClass.INTERNAL
THREE = (
    Edit("notes/gone.md", "gone", None),
    Edit("notes/a.md", "old\r\n", "new\r\n"),
    Edit("areas/made.md", None, "made"),
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A vault with its folders and two internal notes."""
    root = tmp_path / "vault"
    (root / "_system").mkdir(parents=True)
    for cls, folders in layout.SUBDIRS.items():
        for folder in folders:
            (root / layout.CLASS_DIRS[cls] / folder).mkdir(parents=True)
    _write(root, "notes/a.md", "old\r\n")
    _write(root, "notes/gone.md", "gone")
    return root


def _write(root: Path, rel: str, text: str) -> None:
    """Write an internal note by hand."""
    (root / "internal" / rel).write_bytes(text.encode())


def _files(root: Path) -> dict[str, bytes]:
    """Every file in the class folders, hidden ones too."""
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and "_system" not in path.parts
    }


def _records(root: Path) -> list[str]:
    """The names in the records' folder."""
    folder = root / "_system" / "changes"
    return sorted(os.listdir(folder)) if folder.exists() else []


def _commit(root: Path, *edits: Edit, **fields: Any) -> Change:
    """Commit an internal change by Atlas."""
    known: dict[str, Any] = {"actor": "atlas", "kind": "edit", "now": NOW}
    return changes.commit(root, fields.pop("cls", INTERNAL), edits, **(known | fields))


def test_new_replaced_and_removed_notes(root: Path) -> None:
    """The notes are right to the byte, and the record is what came back."""
    done = _commit(root, *THREE, action="act-1")
    assert _files(root) == {"internal/notes/a.md": b"new\r\n", "internal/areas/made.md": b"made"}
    assert done.state == "done"
    assert (done.edits, done.action, done.at) == (THREE, "act-1", "2026-01-01T12:00:00+00:00")
    assert changes.load(root, done.id) == done
    assert _records(root) == [f"{done.id}.json"]
    assert (root / "internal/notes/a.md").stat().st_nlink == 1


@pytest.mark.parametrize("cls", list(DataClass))
def test_a_move_in_each_class(root: Path, cls: DataClass) -> None:
    """Out of one folder and into another of the same class."""
    folder = root / layout.CLASS_DIRS[cls]
    (folder / "notes/b.md").write_text("b")
    _commit(root, Edit("notes/b.md", "b", None), Edit("areas/b.md", None, "b"), cls=cls)
    assert (folder / "areas/b.md").read_text() == "b"
    assert not (folder / "notes/b.md").exists()


@pytest.mark.parametrize("mode", [0o600, 0o640])
def test_a_replaced_note_is_not_opened_up(root: Path, mode: int) -> None:
    """The new file has no more permissions than the old one had."""
    note = root / "internal/notes/a.md"
    note.chmod(mode)
    _commit(root, *THREE)
    assert stat.S_IMODE(note.stat().st_mode) == mode


def test_the_time_is_utc(root: Path) -> None:
    """In the id and in the record."""
    now = datetime(2026, 1, 1, 20, 0, 5, tzinfo=timezone(timedelta(hours=-8)))
    done = _commit(root, *THREE, now=now)
    assert done.at == "2026-01-02T04:00:05+00:00"
    assert re.fullmatch(r"chg-20260102-040005-[0-9a-f]{6}", done.id)


NEW = Edit("notes/n.md", None, "n")


@pytest.mark.parametrize(
    ("edits", "fields"),
    [
        ((), {}),
        (tuple(Edit(f"notes/{n}.md", None, "n") for n in range(changes.MAX_EDITS + 1)), {}),
        ((NEW, NEW), {}),
        ((Edit("notes/a.md", "old\r\n", "old\r\n"),), {}),
        ((Edit("notes/n.md", None, None),), {}),
        ((Edit("../x.md", None, "n"),), {}),
        ((Edit("notes/x.txt", None, "n"),), {}),
        ((Edit("notes/n.md", None, "é" * (notes.MAX_NOTE_BYTES // 2 + 1)),), {}),
        ((Edit("notes/n.md", None, "\ud800"),), {}),
        ((NEW,), {"actor": "nobody"}),
        ((NEW,), {"kind": "nothing"}),
        ((NEW,), {"action": "a/b"}),
        ((NEW,), {"undoes": "x"}),
        ((NEW,), {"now": datetime(2026, 1, 1)}),
        ((NEW,), {"now": None}),
    ],
)
def test_a_change_that_is_not_valid(
    root: Path, edits: tuple[Edit, ...], fields: dict[str, Any]
) -> None:
    """One sentence, no record and no note."""
    before = _files(root)
    with pytest.raises(ChangeError) as caught:
        _commit(root, *edits, **fields)
    assert str(caught.value) == "That change isn't valid."
    assert (_files(root), _records(root)) == (before, [])


def test_the_most_edits_and_the_longest_note(root: Path) -> None:
    """The limits themselves are allowed."""
    edits = [Edit(f"notes/{n}.md", None, "n") for n in range(changes.MAX_EDITS - 1)]
    _commit(root, *edits, Edit("notes/long.md", None, "n" * notes.MAX_NOTE_BYTES))
    assert (root / "internal/notes/long.md").stat().st_size == notes.MAX_NOTE_BYTES


@pytest.mark.parametrize(
    "edit",
    [
        Edit("notes/a.md", None, "mine"),
        Edit("notes/a.md", None, "old\r\n"),
        Edit("notes/a.md", "old\n", "new"),
        Edit("notes/b.md", "b", None),
    ],
)
def test_a_note_that_is_something_else(
    root: Path, monkeypatch: pytest.MonkeyPatch, edit: Edit
) -> None:
    """A conflict, before anything is written, a record included."""
    monkeypatch.setattr(changes, "save", lambda *_: pytest.fail("recorded"))
    before = _files(root)
    with pytest.raises(ChangeConflictError):
        _commit(root, NEW, edit)
    assert (_files(root), _records(root)) == (before, [])


def test_no_record_no_change(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The record comes first."""

    def fail(*_: object) -> None:
        raise ChangeError("no")

    before = _files(root)
    monkeypatch.setattr(changes, "save", fail)
    with pytest.raises(ChangeError):
        _commit(root, *THREE)
    assert _files(root) == before


def _break(monkeypatch: pytest.MonkeyPatch, call: int, hand: Any = lambda: None) -> list[Edit]:
    """Make edit number ``call`` fail, after ``hand`` did something; returns the edits tried."""
    make = changes._make
    tried: list[Edit] = []

    def failing(root: Path, cls: DataClass, edit: Edit, temp: str) -> None:
        tried.append(edit)
        if len(tried) == call:
            hand()
            raise OSError("disk")
        make(root, cls, edit, temp)

    monkeypatch.setattr(changes, "_make", failing)
    return tried


@pytest.mark.parametrize("call", [1, 2, 3])
def test_a_failure_puts_everything_back(
    root: Path, monkeypatch: pytest.MonkeyPatch, call: int
) -> None:
    """Whichever edit fails, no note, record or hidden file is different."""
    before = _files(root)
    _break(monkeypatch, call)
    with pytest.raises(OSError, match="disk"):
        _commit(root, *THREE)
    assert (_files(root), _records(root)) == (before, [])


@pytest.mark.parametrize("name", ["fsync", "replace", "unlink"])
@pytest.mark.parametrize("call", range(1, 8))
def test_the_disk_refuses_once(
    root: Path, monkeypatch: pytest.MonkeyPatch, name: str, call: int
) -> None:
    """A refused call anywhere in the edits leaves the whole change or nothing of it."""
    before, real, count = _files(root), getattr(os, name), 0
    save = changes.save

    def once(*args: Any, **kwargs: Any) -> Any:
        nonlocal count
        count += 1
        if count == call:
            raise OSError("disk")
        return real(*args, **kwargs)

    def saved(*args: Any) -> None:
        """Records are saved on a good disk."""
        with monkeypatch.context() as good:
            good.setattr(os, name, real)
            save(*args)

    monkeypatch.setattr(changes, "save", saved)
    monkeypatch.setattr(os, name, once)
    try:
        _commit(root, *THREE)
    except OSError:
        assert (_files(root), _records(root)) == (before, [])
    else:
        assert count < call
        assert (root / "internal/areas/made.md").read_text() == "made"


def test_what_cannot_be_put_back_is_kept_on_record(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last edit made is tried first; the record stays when the disk refuses that too."""
    make, tried = changes._make, []

    def failing(where: Path, cls: DataClass, edit: Edit, temp: str) -> None:
        tried.append(edit.rel)
        if len(tried) in (3, 4):
            raise OSError("disk")
        make(where, cls, edit, temp)

    monkeypatch.setattr(changes, "_make", failing)
    with pytest.raises(OSError, match="disk"):
        _commit(root, *THREE)
    assert tried == ["areas/made.md", "notes/a.md", "notes/gone.md", "notes/a.md", "areas/made.md"]
    assert _files(root) == {"internal/notes/a.md": b"new\r\n", "internal/notes/gone.md": b"gone"}
    (record,) = changes.recent(root, [INTERNAL])
    assert record.state == "started"


def test_files_and_folders_are_synced(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two files are written and three edits change a folder."""
    monkeypatch.delattr(fcntl, "F_FULLFSYNC", raising=False)
    fsync, kinds = os.fsync, []

    def spy(fd: int) -> None:
        kinds.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        fsync(fd)

    monkeypatch.setattr(changes, "save", lambda *_: None)
    monkeypatch.setattr(os, "fsync", spy)
    _commit(root, *THREE)
    assert kinds == [False, True, False, True, True]


def test_a_hand_edit_is_not_put_back(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A note edited after its edit keeps that text, and the record stays to tell."""
    _break(monkeypatch, 3, lambda: _write(root, "notes/a.md", "by hand"))
    with pytest.raises(OSError, match="disk"):
        _commit(root, *THREE)
    assert _files(root) == {"internal/notes/a.md": b"by hand", "internal/notes/gone.md": b"gone"}
    (record,) = changes.recent(root, [INTERNAL])
    assert record.state == "started"


def test_a_note_edited_after_the_check(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each note is compared again right before its edit."""
    save = changes.save

    def slow(where: Path, change: Change) -> None:
        save(where, change)
        _write(root, "notes/a.md", "by hand")

    monkeypatch.setattr(changes, "save", slow)
    with pytest.raises(ChangeConflictError):
        _commit(root, *THREE)
    assert _files(root) == {"internal/notes/a.md": b"by hand", "internal/notes/gone.md": b"gone"}
    assert _records(root) == []


@pytest.mark.parametrize("text", ["by hand", "n"])
def test_a_name_taken_at_the_last_moment(
    root: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    """A note that appeared after the compare is neither replaced nor removed."""
    make = changes._make

    def late(where: Path, cls: DataClass, edit: Edit, temp: str) -> None:
        _write(root, NEW.rel, text)
        make(where, cls, edit, temp)

    monkeypatch.setattr(changes, "_make", late)
    with pytest.raises(ChangeConflictError):
        _commit(root, NEW)
    assert (root / "internal" / NEW.rel).read_text() == text
    assert _records(root) == []


def test_only_the_last_save_fails(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The change stands and can still be undone."""
    save = changes.save

    def fail_done(where: Path, change: Change) -> None:
        if change.state == "done":
            raise ChangeError("no")
        save(where, change)

    monkeypatch.setattr(changes, "save", fail_done)
    change = _commit(root, *THREE)
    assert change.state == "started"
    assert changes.load(root, change.id) == change
    assert (root / "internal/notes/a.md").read_bytes() == b"new\r\n"


def test_new_notes_first_and_removed_ones_last(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """So a crash can't lose a note that moves."""
    tried = _break(monkeypatch, 99)
    _commit(root, *THREE)
    assert tried == [THREE[2], THREE[1], THREE[0]]


def test_a_linked_folder(root: Path, tmp_path: Path) -> None:
    """Nothing is written through a link."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "internal/areas").rmdir()
    (root / "internal/areas").symlink_to(outside)
    with pytest.raises((ChangeError, OSError)):
        _commit(root, Edit("areas/x.md", None, "x"))
    assert list(outside.iterdir()) == []


def test_ten_at_once(root: Path) -> None:
    """The same note from ten threads: one wins, and nothing is mixed."""

    def add(number: int) -> bool:
        try:
            _commit(root, Edit("notes/a.md", "old\r\n", f"old\r\n{number}\n"))
        except ChangeConflictError:
            return False
        return True

    with ThreadPoolExecutor(10) as pool:
        won = list(pool.map(add, range(10)))
    assert won.count(True) == 1
    assert (root / "internal/notes/a.md").read_text().endswith(f"{won.index(True)}\n")
    assert len(_records(root)) == 1


def test_nothing_stays_open(root: Path) -> None:
    """Good and refused changes close their files."""
    before = len(os.listdir("/dev/fd"))
    _commit(root, *THREE)
    with pytest.raises(ChangeConflictError):
        _commit(root, *THREE)
    assert len(os.listdir("/dev/fd")) == before


def test_ids_are_made_one_at_a_time(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two changes in the same second can't take the same id."""
    made, new_id = [], changes._new_id

    def spy(where: Path, now: datetime) -> str:
        with ThreadPoolExecutor(1) as pool:
            made.append(pool.submit(changes._lock.acquire, False).result())
        return new_id(where, now)

    monkeypatch.setattr(changes, "_new_id", spy)
    _commit(root, NEW)
    assert made == [False]


@pytest.mark.parametrize("works", [True, False])
def test_the_drive_is_synced_on_macos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, works: bool
) -> None:
    """Its own call where there is one, and fsync when the disk doesn't know that."""
    calls: list[object] = []

    def full(_: int, command: int) -> None:
        calls.append(command)
        if not works:
            raise OSError("unknown")

    monkeypatch.setattr(changes.fcntl, "F_FULLFSYNC", 51, raising=False)
    monkeypatch.setattr(changes.fcntl, "fcntl", full)
    monkeypatch.setattr(os, "fsync", lambda _: calls.append("fsync"))
    changes._sync(3)
    assert calls == ([51] if works else [51, "fsync"])


def test_ids_that_are_all_taken(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An earlier record is never replaced, and trying ends."""
    monkeypatch.setattr(changes.secrets, "token_hex", lambda _: "abcdef")
    first = _commit(root, NEW)
    with pytest.raises(ChangeError, match="couldn't be recorded"):
        _commit(root, Edit("notes/m.md", None, "m"))
    assert changes.load(root, first.id) == first
    assert not (root / "internal/notes/m.md").exists()


def _while_writing(monkeypatch: pytest.MonkeyPatch, text: bytes, hand: Any) -> None:
    """Run ``hand`` while a file with ``text`` is written."""
    write = changes._write_all

    def slow(fd: int, data: bytes) -> None:
        write(fd, data)
        if data == text:
            hand()

    monkeypatch.setattr(changes, "_write_all", slow)


def test_a_note_edited_while_its_new_text_is_written(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is compared once more right before it is replaced."""
    _while_writing(monkeypatch, b"new\r\n", lambda: _write(root, "notes/a.md", "by hand"))
    with pytest.raises(ChangeConflictError):
        _commit(root, *THREE)
    assert _files(root) == {"internal/notes/a.md": b"by hand", "internal/notes/gone.md": b"gone"}
    assert _records(root) == []


def test_a_failed_write_removes_only_its_own_file(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another program put its file there before the write failed."""

    def swap() -> None:
        (root / "internal" / NEW.rel).unlink()
        _write(root, NEW.rel, "by hand")
        raise OSError("disk")

    _while_writing(monkeypatch, b"n", swap)
    with pytest.raises(OSError, match="disk"):
        _commit(root, NEW)
    assert (root / "internal" / NEW.rel).read_text() == "by hand"


def test_a_name_that_turns_unsafe_puts_the_rest_back(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The layout's own refusal while a note is made undoes the edits before it, like a full disk."""
    before = _files(root)
    real = layout._open_leaf

    def open_leaf(parent: int, name: str, *, create: bool) -> int:
        if create and name == "second.md":
            raise layout.VaultPathError("a second name")
        return real(parent, name, create=create)

    monkeypatch.setattr(layout, "_open_leaf", open_leaf)
    with pytest.raises(OSError, match="place changed"):
        _commit(root, Edit("notes/first.md", None, "1"), Edit("notes/second.md", None, "2"))
    assert _files(root) == before
    assert _records(root) == []
