"""The change journal: what the platform changed in the notes, and how to take it back.

The Owner must be able to revert anything the platform did to a note. So the vault service makes
every change to a note through :func:`commit`, which first records the note's path and whole text
before and after. :func:`undo` puts the earlier text back, but only while the notes still hold what
the change left, so an edit the Owner made later is never lost. An undo is a recorded change too
and can itself be undone.

Records live in ``_system/changes/``, one JSON file each. They hold note text of every class, so
only aivault can open the folder (mode 0o700), and no answer or log may carry a record's text.
Records stay until the Owner removes one with :func:`forget`. They are in the backup, unlike the
rest of ``_system``, so undo survives a disk loss (queue task bk2).

The callers decide who may change or undo what; nothing here checks a user, an approval or a
passkey. The docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

import fcntl
import json
import os
import re
import secrets
import stat
import threading
from collections.abc import Collection, Iterator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import UTC as _UTC
from datetime import datetime
from pathlib import Path

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes

FOLDER = "changes"
"""The records' folder inside ``_system``."""
VERSION = 1
CHANGE_ID = r"chg-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"
"""A change id, matched with ``re.fullmatch``; ids sort by time (UTC). The file is ``<id>.json``."""
ACTION_ID = r"[a-z0-9][a-z0-9-]{0,63}"
"""The id an approved action has across systems, matched with ``re.fullmatch``."""
ACTORS = ("owner", "atlas", "job")
"""Whose request it was: the Owner's own tap in Brain, an approved Atlas action, or a job
or model tool saving a draft."""
KINDS = ("capture", "draft", "note", "file", "edit", "undo")
STATES = ("started", "done", "undone")
"""``started``: the record is written and the notes may be partly changed (a crash leaves this)."""
MAX_EDITS = 20
RECENT_MAX = 50


class ChangeError(ValueError):
    """The change can't be made or undone; the message is a fixed sentence that is safe to show."""


class ChangeConflictError(ChangeError):
    """A note is not what the change expects, so nothing was changed."""


@dataclass(frozen=True)
class Edit:
    """One note before and after: a new note has no ``before``, a removed one no ``after``."""

    rel: str
    """The path in the class folder."""
    before: str | None
    after: str | None


@dataclass(frozen=True)
class Change:
    """One recorded change. A move is two edits: the new path appears, the old one goes."""

    id: str
    at: str
    """When, as ``YYYY-MM-DDTHH:MM:SS+00:00``."""
    actor: str
    kind: str
    cls: DataClass
    edits: tuple[Edit, ...]
    action: str = ""
    """The approved action's id, or ``""`` for the Owner's own tap and for jobs."""
    undoes: str = ""
    """The change this one took back, or ``""``."""
    state: str = "started"


_lock = threading.RLock()
"""Held by every change, undo and removal of a record; an undo makes its change inside it."""
_CONFLICT = "The note changed or moved since then, so nothing was changed."


def _sync(fd: int) -> None:
    """Have a file or folder on the disk itself, not only on its way there."""
    full = getattr(fcntl, "F_FULLFSYNC", None)  # On macOS fsync stops at the drive's own memory.
    if full is not None:
        with suppress(OSError):  # Not every disk knows it; fsync is what is left then.
            fcntl.fcntl(fd, full)
            return
    os.fsync(fd)


@contextmanager
def _records_dir(root: Path, *, create: bool = False) -> Iterator[int]:
    """Anchor each component before descending, including the shared system folder."""
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as stack:
        vault = os.open(root, flags)
        stack.callback(os.close, vault)
        system = os.open(layout.SYSTEM, flags, dir_fd=vault)
        stack.callback(os.close, system)
        if create:
            with suppress(FileExistsError):
                os.mkdir(FOLDER, mode=0o700, dir_fd=system)
                _sync(system)
        folder = os.open(FOLDER, flags, dir_fd=system)
        stack.callback(os.close, folder)
        info = os.fstat(folder)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise OSError
        yield folder


def _write_all(fd: int, data: bytes) -> None:
    """Write the entire payload before publishing a file, including on a short write."""
    remaining = memoryview(data)
    while remaining:
        written = os.write(fd, remaining)
        if written <= 0:
            raise OSError
        remaining = remaining[written:]
    _sync(fd)


def _write_record(folder: int, change_id: str, data: bytes) -> None:
    """Replace one journal entry by name beneath the open records directory."""
    name = f"{change_id}.json"
    tmp = f".{change_id}.tmp"
    with suppress(FileNotFoundError):
        previous = os.stat(name, dir_fd=folder, follow_symlinks=False)
        if not stat.S_ISREG(previous.st_mode) or previous.st_nlink != 1:
            raise OSError
    # A crash may have left the temporary name, including before a state update.
    with suppress(FileNotFoundError):
        stale = os.stat(tmp, dir_fd=folder, follow_symlinks=False)
        if not stat.S_ISREG(stale.st_mode) or stale.st_nlink != 1:
            raise OSError
        os.unlink(tmp, dir_fd=folder)
    flags = os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW
    fd = os.open(tmp, flags, 0o600, dir_fd=folder)
    try:
        try:
            _write_all(fd, data)
        finally:
            os.close(fd)
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp, dir_fd=folder)
        raise
    _sync(folder)


def _record(change: Change) -> dict[str, object]:
    """Build the JSON-serialisable dict for a change record.

    Args:
        change: The change to serialise.

    Returns:
        A dict with ``version``, every field of :class:`Change` by name,
        ``cls`` as the lower-case class name, and ``edits`` as a list of
        objects with ``rel``, ``before`` and ``after``.
    """
    edits_list = [{"rel": e.rel, "before": e.before, "after": e.after} for e in change.edits]
    return {
        "version": VERSION,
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


def read_note(root: Path, cls: DataClass, rel: str) -> str | None:
    """A note's exact text through ``layout.open_note``, or None when there is no such note.

    Bytes are decoded as strict UTF-8 with no change to line ends.

    Args:
        root: The vault root.
        cls: The note's class.
        rel: Its path in the class folder.

    Returns:
        The text, or None when the note or a folder on the way does not exist.

    Raises:
        ChangeError: "That note can't be changed here." for an unsafe path, a link, more than
            ``notes.MAX_NOTE_BYTES`` bytes, or bytes that are not UTF-8.
        OSError: The note can't be read.
    """
    try:
        fd = layout.open_note(root, cls, rel)
    except FileNotFoundError:
        return None
    except layout.VaultPathError:
        raise ChangeError("That note can't be changed here.") from None
    try:
        data = b""
        while True:
            chunk = os.read(fd, notes.MAX_NOTE_BYTES + 1 - len(data))
            if not chunk:
                break
            data += chunk
            if len(data) > notes.MAX_NOTE_BYTES:
                raise ChangeError("That note can't be changed here.") from None
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise ChangeError("That note can't be changed here.") from None
    except OSError:
        raise
    finally:
        os.close(fd)


def save(root: Path, change: Change) -> None:
    """Write a change's record whole or not at all, replacing its earlier state.

    The folder is made with mode 0o700 when missing; a symbolic link there is refused. The JSON
    object has ``version``, every field of :class:`Change` by name, ``cls`` as the lower-case class
    name and ``edits`` as a list of objects with ``rel``, ``before`` and ``after``. It goes to
    ``.<id>.tmp`` with mode 0o600, is synced, renamed to ``<id>.json``, and the folder is synced. A
    failure removes the temporary file.

    Args:
        root: The vault root.
        change: The change.

    Raises:
        ChangeError: "The change couldn't be recorded, so nothing was changed." for any
            ``OSError`` and for a link, ``from None``.
    """
    if not isinstance(change.id, str) or not re.fullmatch(CHANGE_ID, change.id):
        raise ChangeError("The change couldn't be recorded, so nothing was changed.") from None
    try:
        encoded = json.dumps(_record(change), ensure_ascii=False).encode("utf-8")
        with _lock, _records_dir(root, create=True) as folder:
            _write_record(folder, change.id, encoded)
    except (OSError, ValueError):
        raise ChangeError("The change couldn't be recorded, so nothing was changed.") from None


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject conflicting fields in either a record or one of its edits."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _read_record(folder: int, change_id: str) -> object:
    """Bound the read even if a file grows after its size check."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(f"{change_id}.json", flags, dir_fd=folder)
    try:
        info = os.fstat(fd)
        # Each byte can expand to a six-byte JSON escape. Budget for two
        # complete versions per edit, paths and a small amount of metadata.
        limit = MAX_EDITS * (6 * (2 * notes.MAX_NOTE_BYTES + layout.MAX_PATH) + 1024)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise ValueError
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError
    finally:
        os.close(fd)
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique)


def _edit(value: object) -> Edit:
    """Validate the representation before treating any field as a path or note."""
    if not isinstance(value, dict) or value.keys() != {"rel", "before", "after"}:
        raise ValueError
    rel, before, after = value["rel"], value["before"], value["after"]
    if not isinstance(rel, str) or not rel.endswith(layout.NOTE_SUFFIX) or before == after:
        raise ValueError
    for text in (before, after):
        if text is not None and (
            not isinstance(text, str) or len(text.encode("utf-8")) > notes.MAX_NOTE_BYTES
        ):
            raise ValueError
    return Edit(rel, before, after)


def _metadata(row: dict[str, object]) -> dict[str, str]:
    """Check all scalar fields without coercing booleans, numbers or nulls."""
    required = {"id", "at", "actor", "kind", "cls", "action", "undoes", "state"}
    text = {key: value for key, value in row.items() if isinstance(value, str)}
    if text.keys() != required or row.keys() != required | {"version", "edits"}:
        raise ValueError
    if type(row["version"]) is not int or row["version"] != VERSION:
        raise ValueError
    if text["actor"] not in ACTORS or text["kind"] not in KINDS or text["state"] not in STATES:
        raise ValueError
    if not re.fullmatch(CHANGE_ID, text["id"]):
        raise ValueError
    if text["action"] and not re.fullmatch(ACTION_ID, text["action"]):
        raise ValueError
    if text["undoes"] and not re.fullmatch(CHANGE_ID, text["undoes"]):
        raise ValueError
    at = text["at"]
    if not at.endswith("+00:00") or datetime.fromisoformat(at).isoformat(timespec="seconds") != at:
        raise ValueError
    return text


def _change(value: object) -> Change:
    """Decode an exact, versioned record. A bad final edit invalidates the whole record."""
    if not isinstance(value, dict):
        raise ValueError
    fields = _metadata(value)
    cls = next((c for c in layout.CLASS_DIRS if c.name.lower() == fields["cls"]), None)
    raw = value["edits"]
    if cls is None or not isinstance(raw, list) or not 1 <= len(raw) <= MAX_EDITS:
        raise ValueError
    edits = tuple(_edit(entry) for entry in raw)
    if len({layout.parts(edit.rel, cls) for edit in edits}) != len(edits):
        raise ValueError
    return Change(
        id=fields["id"],
        at=fields["at"],
        actor=fields["actor"],
        kind=fields["kind"],
        cls=cls,
        edits=edits,
        action=fields["action"],
        undoes=fields["undoes"],
        state=fields["state"],
    )


def load(root: Path, change_id: str) -> Change:
    """One record, checked: the version, every field's type, and values from the constants above.

    Args:
        root: The vault root.
        change_id: The id; anything but a full match of :data:`CHANGE_ID` is "not recorded".

    Returns:
        The change.

    Raises:
        ChangeError: "That change isn't recorded." or "That change's record can't be read.",
            ``from None``.
    """
    if not isinstance(change_id, str) or not re.fullmatch(CHANGE_ID, change_id):
        raise ChangeError("That change isn't recorded.") from None
    try:
        with _records_dir(root) as folder:
            change = _change(_read_record(folder, change_id))
    except FileNotFoundError:
        raise ChangeError("That change isn't recorded.") from None
    except (OSError, ValueError, RecursionError):
        raise ChangeError("That change's record can't be read.") from None
    if change.id != change_id:
        raise ChangeError("That change's record can't be read.") from None
    return change


def recent(root: Path, classes: Collection[DataClass], limit: int = RECENT_MAX) -> list[Change]:
    """The newest changes in ``classes``, newest first, at most ``limit``.

    Reads records one at a time from the newest name and stops once it has enough. Names that are
    not ``<id>.json`` and records that can't be read are left out. A missing folder gives ``[]``.

    Args:
        root: The vault root.
        classes: The classes the caller may see.
        limit: 1 to :data:`RECENT_MAX`.

    Returns:
        The changes, note text included: the caller must not pass that on.
    """
    if not classes:
        return []
    limit = min(RECENT_MAX, max(1, limit))
    try:
        with _records_dir(root) as folder:
            names = os.listdir(folder)
    except OSError:
        return []
    selected: list[Change] = []
    for name in sorted(names, reverse=True):
        if not name.endswith(".json") or not re.fullmatch(CHANGE_ID, name[:-5]):
            continue
        try:
            record = load(root, name[:-5])
        except ChangeError:
            continue
        if record.cls in classes:
            selected.append(record)
            if len(selected) == limit:
                break
    return selected


def _stamp(now: datetime) -> str:
    """The time as a record holds it."""
    return now.astimezone(_UTC).isoformat(timespec="seconds")


def _new_id(root: Path, now: datetime) -> str:
    """A change id that no record has yet.

    Args:
        root: The vault root.
        now: The time, with a time zone.

    Returns:
        The id.

    Raises:
        ChangeError: Every id tried is taken, which chance alone doesn't do.
    """
    for _ in range(8):
        change_id = f"chg-{now.astimezone(_UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        if not os.path.lexists(root / layout.SYSTEM / FOLDER / f"{change_id}.json"):
            return change_id
    raise ChangeError("The change couldn't be recorded, so nothing was changed.")


def _valid(change: Change) -> bool:
    """Whether a new change may be made: its record must read back as the same change."""
    try:
        return _change(_record(change)) == change
    except (TypeError, ValueError):
        return False


def _write_file(parent: int, name: str, text: str, mode: int = layout.NEW_MODE) -> None:
    """Write a new file in an open folder, down to the disk; a failed one is removed again.

    Args:
        parent: The folder's descriptor.
        name: The file's name; nothing may have it.
        text: The whole text.
        mode: The most the file's permissions may be.

    Raises:
        OSError: The name is taken or the disk refused.
    """
    fd = layout._open_leaf(parent, name, create=True)
    try:
        ours = os.fstat(fd)
        try:
            os.fchmod(fd, ours.st_mode & mode)
            _write_all(fd, text.encode("utf-8"))
        except OSError:
            # Another program may have put its own file there while this one was written.
            if os.path.samestat(ours, os.stat(name, dir_fd=parent, follow_symlinks=False)):
                os.unlink(name, dir_fd=parent)
            raise
    finally:
        os.close(fd)


def _replace_file(root: Path, cls: DataClass, edit: Edit, parent: int, temp: str) -> None:
    """Put a note's new text in place of the old one in a single step.

    Writing takes a moment, so the note is compared again right before that step.

    Args:
        root: The vault root.
        cls: The note's class.
        edit: The edit, with both texts.
        parent: The descriptor of the note's folder.
        temp: The hidden file's name.

    Raises:
        ChangeConflictError: The note was changed meanwhile, so nothing was made.
        ChangeError: The note can't be read any more.
        OSError: The disk refused.
    """
    name = layout.parts(edit.rel, cls)[-1]
    mode = os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode
    _write_file(parent, temp, edit.after or "", mode)
    try:
        if read_note(root, cls, edit.rel) != edit.before:
            raise ChangeConflictError(_CONFLICT)
        os.replace(temp, name, src_dir_fd=parent, dst_dir_fd=parent)
    except (ChangeError, OSError):
        with suppress(FileNotFoundError):  # The step may have been made and still reported.
            os.unlink(temp, dir_fd=parent)
        raise


def _make(root: Path, cls: DataClass, edit: Edit, temp: str) -> None:
    """Make one edit, whose note the caller has just compared.

    Args:
        root: The vault root.
        cls: The note's class.
        edit: The edit.
        temp: A hidden file name of this change's own, for a note that is replaced.

    Raises:
        ChangeConflictError: The note was changed meanwhile, so nothing was made.
        FileExistsError: A new note's name was taken in the meantime, so nothing was made.
        OSError: The disk refused; the note may still be changed when only a sync failed.
    """  # noqa: DOC502, DOC503 raised by the calls
    *folders, name = layout.parts(edit.rel, cls)
    parent = layout._walk(root, cls, tuple(folders))
    try:
        if edit.after is None:
            os.unlink(name, dir_fd=parent)
        elif edit.before is None:
            _write_file(parent, name, edit.after)
        else:
            _replace_file(root, cls, edit, parent, temp)
        _sync(parent)
    except layout.VaultPathError:  # Something else touched it in the same instant.
        raise OSError("the note's place changed") from None
    finally:
        os.close(parent)


def _make_all(root: Path, change: Change) -> None:
    """Make a recorded change's edits, or put back what was made and raise.

    Args:
        root: The vault root.
        change: The change, already recorded as ``started``.

    Raises:
        ChangeConflictError: A note isn't what the change expects.
        ChangeError: A note can't be read any more.
        OSError: The disk refused.
    """
    # New notes first, removed ones last: a crash can leave a note twice but never lose one.
    order = sorted(
        change.edits, key=lambda e: 0 if e.before is None else 2 if e.after is None else 1
    )
    temp = _temp(change)
    made: list[Edit] = []
    try:
        for edit in order:
            if read_note(root, change.cls, edit.rel) != edit.before:
                raise ChangeConflictError(_CONFLICT)
            made.append(edit)  # Before it is made: a failed sync can leave it made all the same.
            try:
                _make(root, change.cls, edit, temp)
            except (FileExistsError, ChangeError):
                made.pop()  # The file is somebody else's, even if it holds the same text.
                raise ChangeConflictError(_CONFLICT) from None
    except (ChangeError, OSError):
        if _put_back(root, change.cls, made, temp):
            with suppress(OSError):
                _remove_record(root, change.id)
        raise


def _put_back(root: Path, cls: DataClass, made: list[Edit], temp: str) -> bool:
    """Take back edits, the last one first, each only while its note still holds ``after``.

    Args:
        root: The vault root.
        cls: The notes' class.
        made: The edits that were made, or may have been.
        temp: As in :func:`_make`.

    Returns:
        Whether every note is as it was before.
    """
    whole = True
    for edit in reversed(made):
        try:
            text = read_note(root, cls, edit.rel)
            if text == edit.after:
                _make(root, cls, Edit(edit.rel, edit.after, edit.before), temp)
            elif text != edit.before:
                whole = False
        except (ChangeError, OSError):
            whole = False
    return whole


def _remove_record(root: Path, change_id: str) -> bool:
    """Remove one record's file.

    Args:
        root: The vault root.
        change_id: A full match of :data:`CHANGE_ID`.

    Returns:
        False when there is no regular file with that name.

    Raises:
        OSError: It can't be removed.
    """  # noqa: DOC502 raised by the calls
    name = f"{change_id}.json"
    try:
        with _records_dir(root) as folder:
            info = os.stat(name, dir_fd=folder, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                return False
            os.unlink(name, dir_fd=folder)
            _sync(folder)
    except FileNotFoundError:
        return False
    return True


def commit(  # noqa: PLR0913 -- one change and whose it is
    root: Path,
    cls: DataClass,
    edits: tuple[Edit, ...],
    *,
    actor: str,
    kind: str,
    now: datetime,
    action: str = "",
    undoes: str = "",
) -> Change:
    """Record a change, then make it: all of its edits or none.

    One lock in this module covers :func:`commit` and :func:`undo`, because the service answers on
    several threads.

    1. Check: 1 to :data:`MAX_EDITS` edits, no path twice, every path accepted by ``layout.parts``
       and ending in ``.md``, ``before`` and ``after`` different, no ``after`` over
       ``notes.MAX_NOTE_BYTES`` bytes, and ``actor``, ``kind`` and ids from the constants (an
       empty ``action`` or ``undoes`` is fine).
    2. Every note must be exactly its edit's ``before`` (:func:`read_note`).
    3. :func:`save` the record as ``started``. The id comes from ``now`` in UTC and random digits.
    4. Make the edits: new notes first, then replaced ones, then removed ones, so a crash can leave
       a note twice but never lose one. Right before each edit the note is read and compared again
       (an edit in the instant after that is not caught; that is accepted). Folders are opened
       with ``layout._walk`` and every call uses ``dir_fd``. A new note is made with
       ``layout._open_leaf(..., create=True)``. A replaced one is written to a hidden new file
       beside it and renamed over it. Files and then their folder are synced.
    5. :func:`save` it as ``done``. If only that fails, the change stands and stays ``started``,
       which can still be undone.

    When step 4 fails, the edits already made are put back in reverse order, each only if its note
    still holds ``after``. When all are back the record is removed, otherwise it stays
    ``started``. A temporary file never stays behind.

    Args:
        root: The vault root.
        cls: The class of every note in the change; no change crosses classes.
        edits: The notes before and after.
        actor: One of :data:`ACTORS`.
        kind: One of :data:`KINDS`.
        now: The time, with a time zone.
        action: The approved action's id, if any.
        undoes: The change being taken back, if any.

    Returns:
        The recorded change.

    Raises:
        ChangeConflictError: "The note changed or moved since then, so nothing was changed." when
            a note is not its ``before``, in step 2 or 4.
        ChangeError: "That change isn't valid." from step 1; :func:`read_note` and :func:`save`.
        OSError: The disk refused in step 4.
    """  # noqa: DOC502, DOC503 the helpers raise the others
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ChangeError("That change isn't valid.")
    with _lock:
        change = Change(_new_id(root, now), _stamp(now), actor, kind, cls, edits, action, undoes)
        if not _valid(change):
            raise ChangeError("That change isn't valid.")
        if any(read_note(root, cls, edit.rel) != edit.before for edit in edits):
            raise ChangeConflictError(_CONFLICT)
        save(root, change)
        _make_all(root, change)
        done = replace(change, state="done")
        try:
            save(root, done)
        except ChangeError:
            return change
        return done


def _temp(change: Change) -> str:
    """The hidden file beside a note that a change replaces."""
    return f".{change.id}.tmp"


def _drop_temps(root: Path, change: Change) -> None:
    """Remove the hidden files a crash left beside the notes a change replaces.

    Args:
        root: The vault root.
        change: The change that stopped halfway.

    Raises:
        OSError: One can't be removed.
    """  # noqa: DOC502 raised by the calls
    for edit in change.edits:
        if edit.before is None or edit.after is None:
            continue
        with suppress(FileNotFoundError):
            parent = layout._walk(root, change.cls, layout.parts(edit.rel, change.cls)[:-1])
            try:
                os.unlink(_temp(change), dir_fd=parent)
            finally:
                os.close(parent)


def _found(root: Path, change: Change) -> tuple[Edit, ...]:
    """The edits of a change that stopped halfway, as far as they were made.

    A crash can leave a new note cut off. Its edit then has the text that is there, so that undo
    takes it away; the record still holds the whole text.
    """
    found = []
    for edit in change.edits:
        text = read_note(root, change.cls, edit.rel)
        if text == edit.before:
            continue
        cut = edit.before is None and text is not None and (edit.after or "").startswith(text)
        found.append(replace(edit, after=text) if cut else edit)
    return tuple(found)


def undo(root: Path, change_id: str, *, actor: str, now: datetime) -> Change:
    """Take back one change: :func:`commit` its edits with ``before`` and ``after`` swapped.

    For a ``started`` change, an edit whose note already holds ``before`` was never made and is
    left out. When nothing is left the record becomes ``undone`` and no new one is written.

    Afterwards the change is saved as ``undone``. If it was itself an undo, the change it had taken
    back is ``done`` again, so that one can be undone once more (skipped when that record is gone).

    Args:
        root: The vault root.
        change_id: The change to take back.
        actor: Who asked, one of :data:`ACTORS`.
        now: The time, with a time zone.

    Returns:
        The new change of kind ``undo``, or the ``undone`` record when there was nothing to do.

    Raises:
        ChangeError: "That change was already undone."; :func:`load` and :func:`commit`, whose
            conflict means a note was edited or moved after the change.
        OSError: The disk refused.
    """  # noqa: DOC502, DOC503 the helpers raise the OSError
    with _lock:
        change = load(root, change_id)
        if change.state == "undone":
            raise ChangeError("That change was already undone.")
        if actor not in ACTORS:
            raise ChangeError("That change isn't valid.")
        edits = change.edits
        if change.state == "started":
            _drop_temps(root, change)
            edits = _found(root, change)
        undone = replace(change, state="undone")
        if not edits:
            save(root, undone)
            return undone
        back = tuple(Edit(edit.rel, edit.after, edit.before) for edit in edits)
        made = commit(root, change.cls, back, actor=actor, kind="undo", now=now, undoes=change.id)
        # The notes are back. A record that can't be written now must not say that they aren't.
        with suppress(ChangeError):
            save(root, undone)
        if change.undoes:
            with suppress(ChangeError):
                first = load(root, change.undoes)
                whole = {Edit(e.rel, e.after, e.before) for e in change.edits} == set(first.edits)
                save(root, replace(first, state="done" if whole else "started"))
        return made


def forget(root: Path, change_id: str) -> None:
    """Remove one record, with the note text it holds. No note changes and nothing can undo it.

    Holds the module's lock, so no undo of the same change is halfway. A record that can't be read
    is removed too, as long as it is a regular file with that name.

    Args:
        root: The vault root.
        change_id: The change, a full match of :data:`CHANGE_ID`.

    Raises:
        ChangeError: "That change isn't recorded." for another id, no such file, or a link;
            "The record couldn't be removed." for any other ``OSError``, ``from None``.
    """
    if not isinstance(change_id, str) or re.fullmatch(CHANGE_ID, change_id) is None:
        raise ChangeError("That change isn't recorded.")
    try:
        with _lock:
            there = _remove_record(root, change_id)
    except OSError:
        raise ChangeError("The record couldn't be removed.") from None
    if not there:
        raise ChangeError("That change isn't recorded.")
