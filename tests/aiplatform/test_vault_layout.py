"""Vault class folders and safe note paths (spec v2 section 7.1)."""

import os
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from aiplatform.vault.layout import VaultPathError, class_of, open_note, parts

PUB, INT, RES = DataClass.PUBLIC, DataClass.INTERNAL, DataClass.RESTRICTED


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    """A vault with every class's sub-folders and one note in each class."""
    for cls, subs in layout.SUBDIRS.items():
        for sub in subs:
            (tmp_path / layout.CLASS_DIRS[cls] / sub).mkdir(parents=True)
        (tmp_path / layout.CLASS_DIRS[cls] / "notes" / "a.md").write_text(cls.name)
    (tmp_path / layout.INBOX).mkdir()
    (tmp_path / layout.SYSTEM).mkdir()
    return tmp_path


def _read(fd: int) -> str:
    with os.fdopen(fd) as f:
        return f.read()


def test_reads_a_note_in_its_class(vault: Path) -> None:
    """A note opens from its own class folder."""
    assert _read(open_note(vault, INT, "notes/a.md")) == "INTERNAL"


def test_same_path_in_another_class_reads_that_class(vault: Path) -> None:
    """The class picks the folder; a path can't name another class."""
    assert _read(open_note(vault, PUB, "notes/a.md")) == "PUBLIC"


@pytest.mark.parametrize(
    "rel",
    [
        "",
        "/notes/a.md",
        "notes/../../restricted/notes/a.md",
        "notes/./a.md",
        "notes//a.md",
        "notes/.hidden.md",
        ".git/config",
        "notes\\a.md",
        "notes/a\x00.md",
        "notes/a\n.md",
        "notes/a\x7f.md",
        "notes/" + ("y" * 200 + "/") * 6 + "a.md",
        "a.md",
        "notes",
        "../restricted/notes/a.md",
        "x" * 1025,
        "notes/" + "x" * 256,
    ],
)
def test_unsafe_paths_refused(vault: Path, rel: str) -> None:
    """Traversal, absolute, hidden, control-character and over-long paths are refused."""
    with pytest.raises(VaultPathError):
        open_note(vault, INT, rel)


def test_public_has_no_drafts_folder() -> None:
    """Sub-folders are per class: public has no drafts or captures."""
    with pytest.raises(VaultPathError):
        parts("drafts/x.md", PUB)
    assert parts("drafts/x.md", INT) == ("drafts", "x.md")


def test_symlinked_note_refused(vault: Path) -> None:
    """A note that is a symlink (here to a restricted note) is refused."""
    link = vault / "internal" / "notes" / "leak.md"
    link.symlink_to(vault / "restricted" / "notes" / "a.md")
    with pytest.raises(VaultPathError, match="symlink"):
        open_note(vault, INT, "notes/leak.md")


def test_symlinked_folder_refused(vault: Path) -> None:
    """A folder on the way that is a symlink is refused."""
    (vault / "internal" / "projects" / "sub").symlink_to(vault / "restricted" / "notes")
    with pytest.raises(VaultPathError, match="symlink"):
        open_note(vault, INT, "projects/sub/a.md")


def test_symlinked_class_folder_refused(vault: Path) -> None:
    """The class folder itself being a symlink is refused."""
    (vault / "public").rename(vault / "old-public")
    (vault / "public").symlink_to(vault / "restricted")
    with pytest.raises(VaultPathError, match="symlink"):
        open_note(vault, PUB, "notes/a.md")


def test_hard_linked_note_refused(vault: Path) -> None:
    """A second name for a note (which may be another class's) is refused."""
    os.link(vault / "restricted" / "notes" / "a.md", vault / "internal" / "notes" / "h.md")
    with pytest.raises(VaultPathError, match="single-link"):
        open_note(vault, INT, "notes/h.md")


def test_fifo_refused_without_blocking(vault: Path) -> None:
    """A FIFO named like a note is refused rather than hanging the reader."""
    os.mkfifo(vault / "internal" / "notes" / "pipe.md")
    with pytest.raises(VaultPathError, match="regular"):
        open_note(vault, INT, "notes/pipe.md")


def test_folder_named_like_a_note_refused(vault: Path) -> None:
    """A folder is not a note."""
    (vault / "internal" / "notes" / "dir.md").mkdir()
    with pytest.raises(VaultPathError):
        open_note(vault, INT, "notes/dir.md")


def test_file_used_as_folder_refused(vault: Path) -> None:
    """A file in the middle of a path is refused, not read."""
    with pytest.raises(VaultPathError, match="not a folder"):
        open_note(vault, INT, "notes/a.md/b.md")


def test_missing_note_raises_not_found(vault: Path) -> None:
    """A missing note is a plain FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        open_note(vault, INT, "notes/none.md")


def test_create_draft_and_capture(vault: Path) -> None:
    """New notes go into drafts/ or captures/ with group read-write mode."""
    fd = open_note(vault, INT, "drafts/d.md", create=True)
    os.write(fd, b"hi")
    os.close(fd)
    assert (vault / "internal" / "drafts" / "d.md").read_text() == "hi"
    os.close(open_note(vault, INT, "captures/c.md", create=True))
    assert (vault / "internal" / "captures" / "c.md").exists()


def test_create_mode_is_group_read_write(vault: Path) -> None:
    """A new note is created 0660 (before umask): never world-readable."""
    old = os.umask(0)
    try:
        os.close(open_note(vault, RES, "drafts/m.md", create=True))
    finally:
        os.umask(old)
    assert (vault / "restricted" / "drafts" / "m.md").stat().st_mode & 0o777 == 0o660


@pytest.mark.parametrize(
    "rel", ["notes/n.md", "projects/p.md", "drafts/sub/d.md", "drafts/d.txt", "documents/d.md"]
)
def test_create_outside_writable_folders_refused(vault: Path, rel: str) -> None:
    """Creating is only for .md files directly inside drafts/ or captures/."""
    with pytest.raises(VaultPathError):
        open_note(vault, RES, rel, create=True)


def test_create_never_replaces(vault: Path) -> None:
    """Creating over an existing draft fails instead of overwriting it."""
    (vault / "internal" / "drafts" / "d.md").write_text("keep")
    with pytest.raises(FileExistsError):
        open_note(vault, INT, "drafts/d.md", create=True)
    assert (vault / "internal" / "drafts" / "d.md").read_text() == "keep"


def test_create_through_symlink_refused(vault: Path) -> None:
    """A dangling symlink in drafts/ can't be used to write elsewhere."""
    target = vault / "restricted" / "notes" / "planted.md"
    (vault / "internal" / "drafts" / "d.md").symlink_to(target)
    with pytest.raises((VaultPathError, FileExistsError)):
        open_note(vault, INT, "drafts/d.md", create=True)
    assert not target.exists()


def test_symlinked_drafts_folder_refused_on_create(vault: Path) -> None:
    """drafts/ replaced by a symlink to another class's folder is refused."""
    drafts = vault / "internal" / "drafts"
    drafts.rmdir()
    drafts.symlink_to(vault / "restricted" / "drafts")
    with pytest.raises(VaultPathError, match="symlink"):
        open_note(vault, INT, "drafts/x.md", create=True)
    assert not (vault / "restricted" / "drafts" / "x.md").exists()


@pytest.mark.parametrize(
    ("rel", "cls"),
    [
        ("public/notes/a.md", PUB),
        ("internal/x", INT),
        ("restricted", RES),
        ("inbox-untrusted/mail.eml", None),
        ("_system/index.sqlite", None),
        ("publicity/a.md", None),
    ],
)
def test_class_of(rel: str, cls: DataClass | None) -> None:
    """The class comes from the first folder; inbox and _system have none."""
    root = Path("/v")
    assert class_of(root, root / rel) == cls


def test_class_of_outside_root() -> None:
    """A path outside the vault, or the root itself, has no class."""
    assert class_of(Path("/v"), Path("/elsewhere/public/a.md")) is None
    assert class_of(Path("/v"), Path("/v")) is None


def test_every_class_folder_has_a_group() -> None:
    """Each class folder and the inbox map to a vault-* group."""
    for name in [*layout.CLASS_DIRS.values(), layout.INBOX]:
        assert layout.GROUPS[name] == f"vault-{name.split('-')[0]}"


@given(st.text(max_size=80))
def test_parts_never_escapes(rel: str) -> None:
    """Any accepted path is a known sub-folder followed by plain names."""
    try:
        names = parts(rel, INT)
    except VaultPathError:
        return
    assert names[0] in layout.SUBDIRS[INT]
    assert all(n and not n.startswith(".") and "/" not in n for n in names)
    assert "/".join(names) == rel
