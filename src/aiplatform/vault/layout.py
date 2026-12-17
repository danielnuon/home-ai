"""Vault folders, their classes, and safe paths inside them (spec v2 section 7.1).

Every read and write in the vault goes through :func:`open_note`. It walks the path one
folder at a time from the class folder with ``O_NOFOLLOW``, so a symlink anywhere on the way
is refused even if it appears after a check, and a hard-linked note (which could be a second
name for a note of another class) is refused on read. Names that start with a dot are refused
too, which keeps ``.git`` and ``.obsidian`` out of reach.
"""

import errno
import os
import stat
from pathlib import Path

from aiplatform.tool_server.identity import DataClass

VAULT_ROOT = Path("/Users/owner/Vault")
INBOX = "inbox-untrusted"
SYSTEM = "_system"

CLASS_DIRS: dict[DataClass, str] = {
    DataClass.PUBLIC: "public",
    DataClass.INTERNAL: "internal",
    DataClass.RESTRICTED: "restricted",
}
GROUPS: dict[str, str] = {
    "public": "vault-public",
    "internal": "vault-internal",
    "restricted": "vault-restricted",
    INBOX: "vault-inbox",
}
SUBDIRS: dict[DataClass, tuple[str, ...]] = {
    DataClass.PUBLIC: ("areas", "projects", "notes"),
    DataClass.INTERNAL: ("areas", "projects", "notes", "drafts", "captures"),
    DataClass.RESTRICTED: ("areas", "projects", "notes", "drafts", "documents"),
}
WRITABLE = frozenset({"drafts", "captures"})
"""Sub-folders the vault service may create files in without an approval card."""

MAX_PATH = 1024
MAX_NAME = 255
NOTE_SUFFIX = ".md"
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | getattr(os, "O_NONBLOCK", 0)
_NEW_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
NEW_MODE = 0o660


class VaultPathError(ValueError):
    """A vault path that is malformed, outside its class, or not safe to open."""


def parts(rel: str, cls: DataClass) -> tuple[str, ...]:
    """Split a path relative to a class folder, refusing anything that could leave it.

    Args:
        rel: A POSIX path such as ``projects/roof.md``.
        cls: The class whose folder the path is relative to.

    Returns:
        The path's names, first one a known sub-folder of the class.

    Raises:
        VaultPathError: The path is empty, absolute, too long, has an empty, dot or hidden
            name, a backslash or control character, or starts outside the class's sub-folders.
    """
    if not isinstance(rel, str) or not rel or len(rel.encode()) > MAX_PATH:
        raise VaultPathError("path is empty or too long")
    if rel.startswith("/") or "\\" in rel or any(ord(c) < 32 or ord(c) == 127 for c in rel):
        raise VaultPathError("path is absolute or has a backslash or control character")
    names = tuple(rel.split("/"))
    for name in names:
        if not name or name.startswith(".") or len(name.encode()) > MAX_NAME:
            raise VaultPathError("path has an empty, hidden or too long name")
    if len(names) < 2 or names[0] not in SUBDIRS[cls]:
        raise VaultPathError(f"path must start with one of {', '.join(SUBDIRS[cls])}")
    return names


def class_dir(root: Path, cls: DataClass) -> Path:
    """The folder that holds one class's notes."""
    return root / CLASS_DIRS[cls]


def class_of(root: Path, path: Path) -> DataClass | None:
    """The class a vault path belongs to, from its first folder under the root.

    The inbox, ``_system`` and anything outside the root have no class (None): no job reads
    them as notes. This looks at names only; use :func:`open_note` to read or write.
    """
    try:
        first = path.relative_to(root).parts[0]
    except (ValueError, IndexError):
        return None
    return next((c for c, d in CLASS_DIRS.items() if d == first), None)


def _walk(root: Path, cls: DataClass, folders: tuple[str, ...]) -> int:
    """Open the class folder, then each folder below it, never following a symlink."""
    fd = os.open(class_dir(root, cls), _DIR_FLAGS)
    try:
        for name in folders:
            nxt = os.open(name, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = nxt
    except OSError:
        os.close(fd)
        raise
    return fd


def open_note(root: Path, cls: DataClass, rel: str, *, create: bool = False) -> int:
    """Open a note inside one class folder and return its file descriptor.

    Reading opens an existing regular file that has exactly one link. Creating makes a new
    ``.md`` file (never replaces one) directly inside a writable sub-folder (``drafts`` or
    ``captures``). The caller closes the descriptor.

    Args:
        root: The vault root, normally :data:`VAULT_ROOT`.
        cls: The class the caller is cleared for and asked about.
        rel: The note's path relative to the class folder.
        create: Create a new note instead of reading one.

    Returns:
        An open file descriptor, read-only or write-only.

    Raises:
        VaultPathError: The path is unsafe, the note is not a single-link regular file, a
            symlink is on the way, or creating outside a writable sub-folder is asked for.
        FileNotFoundError: A folder or the note does not exist.
        FileExistsError: Creating a note that already exists.
    """  # noqa: DOC503 the OSError re-raised is FileNotFoundError or FileExistsError
    names = parts(rel, cls)
    if create and (len(names) != 2 or names[0] not in WRITABLE):
        raise VaultPathError("new notes go directly inside drafts/ or captures/")
    if create and not names[-1].endswith(NOTE_SUFFIX):
        raise VaultPathError("new notes must end in .md")
    try:
        parent = _walk(root, cls, names[:-1])
    except OSError as exc:
        # Linux reports a symlinked folder under O_DIRECTORY as ENOTDIR, macOS as ELOOP.
        if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
            raise VaultPathError("a folder on the path is a symlink or not a folder") from exc
        raise
    try:
        return _open_leaf(parent, names[-1], create=create)
    finally:
        os.close(parent)


def _open_leaf(parent: int, name: str, *, create: bool) -> int:
    """Open the last name under an open folder, checking what it is."""
    try:
        fd = os.open(name, _NEW_FLAGS if create else _READ_FLAGS, NEW_MODE, dir_fd=parent)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise VaultPathError("the note is a symlink") from exc
        raise
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        os.close(fd)
        raise VaultPathError("not a single-link regular file")
    return fd
