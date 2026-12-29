"""The suggestion store: what Atlas proposes, until the Owner answers (spec v2 section 15.2).

A suggestion is one exact change to one or two notes, a short title and one sentence of why. It
changes nothing. It lives in ``_system/suggestions/``, one JSON file each, which only aivault can
open (mode 0o700). Once it is applied the change journal (``changes.py``) holds the text, so the
record keeps only its titles.

Nothing here checks who asks: ``suggest_desk.py`` and the service do. Queue task ag1 writes the
bodies; the docstrings and constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

import json
import os
import re
import stat
from collections.abc import Generator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass

FOLDER = "suggestions"
"""The records' folder inside ``_system``."""
VERSION = 1
SUGGESTION_ID = r"sug-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"
"""An id, matched with ``re.fullmatch``; ids sort by time (UTC). It is also the ``action`` of the
change it becomes, so it must match ``changes.ACTION_ID`` too. The file is ``<id>.json``."""
KINDS = ("note.create", "note.edit", "note.file", "note.done")
"""What Atlas may suggest. Each one becomes a journal change, which can be undone; there is no
delete. A kind without an undo must never be added."""
STATES = ("open", "asked", "done", "later", "never", "dropped")
"""``open``: waits for the Owner. ``asked``: the Owner tapped Approve and the gate holds it.
``done``: the change was made. ``later``: Not now. ``never``: don't suggest this. ``dropped``: the
note changed or the suggestion got too old."""
WHY_MAX = 240
MAX_RECORD_BYTES = 400_000


class SuggestionError(ValueError):
    """The suggestion can't be used; the message is a fixed sentence that is safe to show."""


@dataclass(frozen=True)
class Suggestion:
    """One proposed change and what became of it."""

    id: str
    at: str
    """When it was made, as ``YYYY-MM-DDTHH:MM:SS+00:00``."""
    cls: DataClass
    kind: str
    rel: str
    """The note it is about; for ``note.create``, the note that led to it."""
    digest: str
    """SHA-256 (hex) of that note's text when the suggestion was made."""
    title: str
    """What it would do, such as ``Mark "Order air filters" done``."""
    did: str
    """The same once done, such as ``Marked "Order air filters" done``."""
    why: str
    """Atlas's sentence; the model wrote it, so it is only ever shown as plain text."""
    edits: tuple[Edit, ...]
    """The exact change; empty once the state is ``done``."""
    state: str = "open"
    moved: str = ""
    """When the state last changed, written like ``at``; ``""`` while it never has."""
    approval: str = ""
    """The gate's approval id while ``asked``."""
    change: str = ""
    """The journal's change id once ``done``."""
    problem: str = ""
    """A fixed sentence about the last failed try, or ``""``."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


@contextmanager
def _suggestion_dir(root: Path, *, create: bool = False) -> Generator[int]:
    """Open the suggestions folder, refusing a symlink at any level."""
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as stack:
        vault = os.open(root, flags)
        stack.callback(os.close, vault)
        if create:
            with suppress(FileExistsError):
                os.mkdir(FOLDER, mode=0o700, dir_fd=vault)
                os.fsync(vault)
        folder = os.open(FOLDER, flags, dir_fd=vault)
        stack.callback(os.close, folder)
        info = os.fstat(folder)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise OSError
        yield folder


def _write_record(folder: int, suggestion_id: str, data: bytes) -> None:
    """Replace one suggestion record by name beneath the open directory."""
    name = f"{suggestion_id}.json"
    tmp = f".{suggestion_id}.tmp"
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
        remaining = memoryview(data)
        while remaining:
            written = os.write(fd, remaining)
            if written <= 0:
                raise OSError
            remaining = remaining[written:]
        os.fsync(fd)
        os.close(fd)
        fd = -1
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        with suppress(OSError):
            if fd != -1:
                os.close(fd)
            os.unlink(tmp, dir_fd=folder)
        raise
    os.fsync(folder)


def _suggestion_record(suggestion: Suggestion) -> dict[str, object]:
    """Build the JSON-serialisable dict for a suggestion record."""
    edits_list = [{"rel": e.rel, "before": e.before, "after": e.after} for e in suggestion.edits]
    return {
        "version": VERSION,
        "id": suggestion.id,
        "at": suggestion.at,
        "cls": suggestion.cls.name.lower(),
        "kind": suggestion.kind,
        "rel": suggestion.rel,
        "digest": suggestion.digest,
        "title": suggestion.title,
        "did": suggestion.did,
        "why": suggestion.why,
        "edits": edits_list,
        "state": suggestion.state,
        "moved": suggestion.moved,
        "approval": suggestion.approval,
        "change": suggestion.change,
        "problem": suggestion.problem,
    }


def _validate_date(date_str: str) -> None:
    """Reject a date that is not ``YYYY-MM-DDTHH:MM:SS+00:00``."""
    if datetime.fromisoformat(date_str).isoformat(timespec="seconds") != date_str:
        raise ValueError


def _validate_cls(name: str) -> DataClass:
    """Validate and return a DataClass from its name."""
    try:
        return DataClass[name.upper()]
    except KeyError:
        raise ValueError from None


def _validate_edits(raw: object) -> tuple[Edit, ...]:
    """Validate and return a tuple of edits from the raw list."""
    if not isinstance(raw, list):
        raise ValueError
    edits = []
    for entry in raw:
        if not isinstance(entry, dict) or entry.keys() != {"rel", "before", "after"}:
            raise ValueError
        edits.append(
            Edit(
                rel=entry["rel"],
                before=entry["before"],
                after=entry["after"],
            )
        )
    return tuple(edits)


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject conflicting fields in either a record or one of its edits."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _suggestion(value: object) -> Suggestion:
    """Decode an exact, versioned record. A bad field invalidates the whole record."""
    if not isinstance(value, dict):
        raise ValueError
    if type(value["version"]) is not int or value["version"] != VERSION:
        raise ValueError
    text = {k: v for k, v in value.items() if isinstance(v, str)}
    required = {
        "id",
        "at",
        "cls",
        "kind",
        "rel",
        "digest",
        "title",
        "did",
        "why",
        "state",
        "moved",
        "approval",
        "change",
        "problem",
    }
    if text.keys() != required or value.keys() != required | {"version", "edits"}:
        raise ValueError
    if not re.fullmatch(SUGGESTION_ID, text["id"]):
        raise ValueError
    _validate_date(text["at"])
    cls_val = _validate_cls(text["cls"])
    if text["kind"] not in KINDS:
        raise ValueError
    if text["state"] not in STATES:
        raise ValueError
    if len(text["why"]) > WHY_MAX:
        raise ValueError
    if text["moved"] != "":
        _validate_date(text["moved"])
    edits = _validate_edits(value["edits"])
    return Suggestion(
        id=text["id"],
        at=text["at"],
        cls=cls_val,
        kind=text["kind"],
        rel=text["rel"],
        digest=text["digest"],
        title=text["title"],
        did=text["did"],
        why=text["why"],
        edits=edits,
        state=text["state"],
        moved=text["moved"],
        approval=text["approval"],
        change=text["change"],
        problem=text["problem"],
    )


def _read_record(folder: int, suggestion_id: str) -> str:
    """Read and return the JSON text for a suggestion record."""
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(f"{suggestion_id}.json", flags, dir_fd=folder)
    try:
        info = os.fstat(fd)
        if info.st_nlink != 1:
            raise SuggestionError("That suggestion can't be read.") from None
        data = b""
        while True:
            chunk = os.read(fd, 8192)
            if not chunk:
                break
            data += chunk
            if len(data) > MAX_RECORD_BYTES:
                raise SuggestionError("That suggestion can't be read.") from None
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise SuggestionError("That suggestion can't be read.") from None
    except OSError:
        raise
    finally:
        os.close(fd)


def save(root: Path, suggestion: Suggestion) -> None:
    """Write a record whole or not at all, replacing its earlier state.

    The folder is made with mode 0o700 when missing; a symbolic link there is refused. The JSON
    object has ``version``, every field of :class:`Suggestion` by name, ``cls`` as the lower-case
    class name and ``edits`` as a list of objects with ``rel``, ``before`` and ``after``. It goes
    to ``.<id>.tmp`` with mode 0o600, is synced, renamed to ``<id>.json``, and the folder is
    synced. A failure removes the temporary file.

    Args:
        root: The vault root.
        suggestion: The suggestion.

    Raises:
        SuggestionError: "The suggestion couldn't be saved." for any ``OSError``, a link, an id
            that is not a full match of :data:`SUGGESTION_ID`, or more than
            :data:`MAX_RECORD_BYTES` bytes, ``from None``.
    """
    if not isinstance(suggestion.id, str) or not re.fullmatch(SUGGESTION_ID, suggestion.id):
        raise SuggestionError("The suggestion couldn't be saved.") from None
    try:
        encoded = json.dumps(_suggestion_record(suggestion), ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_RECORD_BYTES:
            raise SuggestionError("The suggestion couldn't be saved.") from None
        with _suggestion_dir(root, create=True) as folder:
            _write_record(folder, suggestion.id, encoded)
    except (OSError, ValueError):
        raise SuggestionError("The suggestion couldn't be saved.") from None


def load(root: Path, suggestion_id: str) -> Suggestion:
    """One record, checked: the version, every field's type, and values from the constants above.

    Only a regular file with one name, opened without following a link, and at most
    :data:`MAX_RECORD_BYTES` bytes is read. The record's ``id`` must be the file's.

    Args:
        root: The vault root.
        suggestion_id: The id; anything but a full match of :data:`SUGGESTION_ID` is "gone".

    Returns:
        The suggestion.

    Raises:
        SuggestionError: "That suggestion is gone." or "That suggestion can't be read.",
            ``from None``.
    """
    if not isinstance(suggestion_id, str) or not re.fullmatch(SUGGESTION_ID, suggestion_id):
        raise SuggestionError("That suggestion is gone.") from None
    try:
        with _suggestion_dir(root) as folder:
            raw = _read_record(folder, suggestion_id)
            value = json.loads(raw, object_pairs_hook=_unique)
            suggestion = _suggestion(value)
    except FileNotFoundError:
        raise SuggestionError("That suggestion is gone.") from None
    except (OSError, ValueError, RecursionError):
        raise SuggestionError("That suggestion can't be read.") from None
    if suggestion.id != suggestion_id:
        raise SuggestionError("That suggestion can't be read.") from None
    return suggestion


def _try_add(folder: int, name: str, results: list[Suggestion]) -> None:
    """Try to add one suggestion from a directory entry."""
    if not name.endswith(".json"):
        return
    base = name[:-5]
    if not re.fullmatch(SUGGESTION_ID, base):
        return
    try:
        raw = _read_record(folder, base)
        value = json.loads(raw, object_pairs_hook=_unique)
        suggestion = _suggestion(value)
        results.append(suggestion)
    except (OSError, ValueError, RecursionError, SuggestionError):
        pass


def every(root: Path) -> list[Suggestion]:
    """Every record that can be read, newest first. Others are left out; no folder gives ``[]``.

    Args:
        root: The vault root.

    Returns:
        The suggestions, note text included: the caller must not log it.
    """
    try:
        with _suggestion_dir(root) as folder:
            entries = os.listdir(folder)
    except FileNotFoundError:
        return []
    results: list[Suggestion] = []
    try:
        with _suggestion_dir(root) as folder:
            for name in sorted(entries, reverse=True):
                _try_add(folder, name, results)
    except FileNotFoundError:
        pass
    return results


def remove(root: Path, suggestion_id: str) -> None:
    """Delete one record. A record that is already gone is fine.

    Args:
        root: The vault root.
        suggestion_id: The id.

    Raises:
        SuggestionError: "That suggestion is gone." for an id that is not a full match of
            :data:`SUGGESTION_ID`; "The suggestion couldn't be removed." for any other
            ``OSError``, ``from None``.
    """
    if not isinstance(suggestion_id, str) or not re.fullmatch(SUGGESTION_ID, suggestion_id):
        raise SuggestionError("That suggestion is gone.") from None
    try:
        with _suggestion_dir(root) as folder:
            os.unlink(f"{suggestion_id}.json", dir_fd=folder)
    except FileNotFoundError:
        pass
    except OSError:
        raise SuggestionError("The suggestion couldn't be removed.") from None
