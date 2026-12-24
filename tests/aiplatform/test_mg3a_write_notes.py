"""Migrated notes reach the vault whole, and never over another file."""

import os
import stat
from collections.abc import Callable
from pathlib import Path

import pytest

from aiplatform.vault import layout, migration_write
from aiplatform.vault.migrate import MigrationError
from aiplatform.vault.migration_write import write_notes

ROOF = ("cases", "id-c1", "notes/cases/roof-c1.md", "# Roof\n\nCall the caf\u00e9.\n")
DOOR = ("cases", "id-c2", "notes/cases/door-c2.md", "# Door\r\n")
SHED = ("projects", "id-p1", "projects/shed-p1.md", "# Shed\n")
BATCH = (ROOF, DOOR, SHED)
COUNTS = {"cases": 2, "obligations": 0, "assets": 0, "projects": 1, "leads": 0}


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    """A vault with the two folders that must exist."""
    for name in ("notes", "projects"):
        (tmp_path / "internal" / name).mkdir(parents=True)
    return tmp_path


def at(vault: Path, note: tuple[str, str, str, str]) -> Path:
    """Where a note goes."""
    return vault / "internal" / note[2]


def put(vault: Path, note: tuple[str, str, str, str], data: bytes) -> Path:
    """Put other bytes at a note's path."""
    path = at(vault, note)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return path


def files(vault: Path) -> list[str]:
    """Every file and link in the vault."""
    return sorted(str(p.relative_to(vault)) for p in vault.rglob("*") if not p.is_dir())


def refused(vault: Path, *batch: tuple[str, str, str, str]) -> None:
    """The batch is refused with a message that names no title, id or path."""
    with pytest.raises(MigrationError) as caught:
        write_notes(vault, batch)
    for word in ("roof", "Roof", "door", "shed", "id-", ".md", str(vault)):
        assert word not in str(caught.value)
    error = caught.value
    assert error.__cause__ is None and (error.__context__ is None or error.__suppress_context__)


def test_notes_are_written_whole(vault: Path) -> None:
    """The exact bytes, all five tables counted, and the made folder's mode."""
    assert write_notes(vault, BATCH) == COUNTS
    assert [at(vault, note).read_bytes() for note in BATCH] == [n[3].encode() for n in BATCH]
    assert len(files(vault)) == 3
    assert stat.S_IMODE(at(vault, ROOF).parent.stat().st_mode) == 0o2770


def test_no_descriptor_stays_open(vault: Path) -> None:
    """A long batch must not run out of descriptors."""
    before = len(os.listdir("/dev/fd"))
    write_notes(vault, BATCH)
    write_notes(vault, BATCH)
    assert len(os.listdir("/dev/fd")) == before


def test_a_second_run_changes_nothing(vault: Path) -> None:
    """Notes already there count as present; a folder already there keeps its mode."""
    write_notes(vault, BATCH)
    at(vault, ROOF).parent.chmod(0o700)
    before = [(at(vault, n).stat().st_mtime_ns, at(vault, n).stat().st_ino) for n in BATCH]
    assert write_notes(vault, BATCH) == COUNTS
    assert [(at(vault, n).stat().st_mtime_ns, at(vault, n).stat().st_ino) for n in BATCH] == before
    assert stat.S_IMODE(at(vault, ROOF).parent.stat().st_mode) == 0o700


def test_a_cut_off_run_is_finished(vault: Path) -> None:
    """What a killed run leaves, the start of a note or an empty file, is written again."""
    put(vault, ROOF, ROOF[3].encode()[:5])
    put(vault, SHED, b"")
    assert write_notes(vault, BATCH) == COUNTS
    assert [at(vault, note).read_bytes() for note in BATCH] == [n[3].encode() for n in BATCH]


def test_someone_elses_cut_off_note_is_refused(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The start of a note that another user made is not ours to remove."""
    path = put(vault, ROOF, b"# R")
    monkeypatch.setattr(os, "geteuid", lambda: path.stat().st_uid + 1)
    refused(vault, *BATCH)
    assert files(vault) == [f"internal/{ROOF[2]}"]


@pytest.mark.parametrize("data", [b"Mine.\n", SHED[3].encode() + b"x"])
def test_another_note_is_never_replaced(vault: Path, data: bytes) -> None:
    """One different file, even the last one looked at, stops the whole batch."""
    path = put(vault, SHED, data)
    refused(vault, *BATCH)
    assert path.read_bytes() == data
    assert files(vault) == [f"internal/{SHED[2]}"]


@pytest.mark.parametrize(
    "rel",
    [
        "notes/leads/a.md",
        "notes/cases/x/a.md",
        "notes/cases/../a.md",
        "/notes/cases/a.md",
        "notes/cases/a.txt",
        "notes/cases/.a.md",
        "notes/cases/\ud800.md",
    ],
)
def test_other_paths_are_refused(vault: Path, rel: str) -> None:
    """A note goes directly into its own table's folder."""
    refused(vault, SHED, ("cases", "id-c1", rel, "x"))
    assert files(vault) == []


@pytest.mark.parametrize("text", ["\ud800", None])
def test_other_texts_are_refused(vault: Path, text: str) -> None:
    """Text that has no bytes is refused before anything is written."""
    refused(vault, SHED, (*ROOF[:3], text))
    assert files(vault) == []


def test_a_repeated_row_is_refused(vault: Path) -> None:
    """The batch check runs before the first write."""
    refused(vault, SHED, SHED)
    assert files(vault) == []


@pytest.mark.parametrize("swap", ["top folder", "folder", "note", "hard link", "file as folder"])
def test_links_are_refused(
    vault: Path, tmp_path_factory: pytest.TempPathFactory, swap: str
) -> None:
    """No link is followed, and the file or folder it names stays as it was."""
    outside = tmp_path_factory.mktemp("outside")
    target = outside / "other.md"
    path = at(vault, ROOF)
    if swap == "top folder":
        path.parent.parent.rmdir()
        path.parent.parent.symlink_to(outside)
    elif swap == "folder":
        path.parent.symlink_to(outside)
    elif swap == "file as folder":
        path.parent.write_text("x")
    else:
        path.parent.mkdir()
        target.write_bytes(b"")  # would pass as our own cut-off note
        path.symlink_to(target) if swap == "note" else path.hardlink_to(target)
    refused(vault, SHED, ROOF)
    assert not at(vault, SHED).exists()
    assert [p.read_bytes() for p in outside.iterdir()] in ([], [b""])


@pytest.mark.parametrize("call", ["_walk", "open_note"])
def test_a_path_that_cant_be_checked(
    vault: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    """A folder or note this user may not read refuses the batch before the first write."""

    def denied(*_args: object) -> int:
        """Refuse as the system does, naming the file."""
        raise PermissionError(13, "Permission denied", "roof-c1.md")

    monkeypatch.setattr(layout, call, denied)
    refused(vault, *BATCH)
    assert files(vault) == []


@pytest.mark.parametrize("name", ["notes", "projects"])
def test_the_top_folders_must_exist(vault: Path, name: str) -> None:
    """A vault that isn't set up is refused, also when the batch doesn't need the folder."""
    (vault / "internal" / name).rmdir()
    refused(vault, SHED if name == "notes" else ROOF)
    assert files(vault) == []


def test_short_writes_are_finished(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A disk that takes one byte at a time still gets the whole note."""
    write = os.write
    monkeypatch.setattr(os, "write", lambda fd, data: write(fd, data[:1]))
    write_notes(vault, BATCH)
    assert at(vault, ROOF).read_bytes() == ROOF[3].encode()


@pytest.mark.parametrize("call", ["write", "fsync"])
def test_a_failed_write_leaves_no_part(
    vault: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    """The disk's own error comes out, that note's file is gone and no descriptor stays open."""
    real: Callable[..., object] = getattr(os, call)
    calls: list[int] = []

    def fail_second(fd: int, *rest: object) -> object:
        """Work for the first note, fail for the second."""
        calls.append(fd)
        if len(calls) == 2:
            raise OSError(28, "No space left on device")
        return real(fd, *rest)

    monkeypatch.setattr(os, call, fail_second)
    with pytest.raises(OSError, match="No space left"):
        write_notes(vault, BATCH)
    assert files(vault) == [f"internal/{ROOF[2]}"]
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(calls[-1])


@pytest.mark.parametrize("found", [b"Mine.\n", ROOF[3].encode()])
def test_a_note_that_appears_after_the_look(
    vault: Path, monkeypatch: pytest.MonkeyPatch, found: bytes
) -> None:
    """Another note put there meanwhile is kept and refused; the wanted one is accepted."""
    look = migration_write._look

    def then_write(root: Path, batch: list[tuple[str, str, bytes]]) -> None:
        """Look, then let someone else write."""
        look(root, batch)
        put(vault, ROOF, found)

    monkeypatch.setattr(migration_write, "_look", then_write)
    if found == b"Mine.\n":
        refused(vault, ROOF)
    else:
        assert write_notes(vault, (ROOF,))["cases"] == 1
    assert at(vault, ROOF).read_bytes() == found


def test_a_note_that_appears_at_the_last_moment(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Between the second look and the write, a new file still isn't replaced."""
    leaf = layout._open_leaf

    def race(parent: int, name: str, *, create: bool) -> int:
        """Someone else makes the file just before we do."""
        if create:
            at(vault, ROOF).write_bytes(b"Mine.\n")
        return leaf(parent, name, create=create)

    monkeypatch.setattr(layout, "_open_leaf", race)
    refused(vault, ROOF)
    assert at(vault, ROOF).read_bytes() == b"Mine.\n"


@pytest.mark.parametrize("found", [b"other", b"\xff", None])
def test_every_note_is_read_back(
    vault: Path, monkeypatch: pytest.MonkeyPatch, found: bytes | None
) -> None:
    """A note that changed or went right after the write is reported."""
    write = migration_write._write_one

    def then_change(parent: int, table: str, name: str, wanted: bytes) -> None:
        """Write, then change or remove the note."""
        write(parent, table, name, wanted)
        at(vault, ROOF).unlink()
        if found is not None:
            at(vault, ROOF).write_bytes(found)

    monkeypatch.setattr(migration_write, "_write_one", then_change)
    refused(vault, ROOF)
