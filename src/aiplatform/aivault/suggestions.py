"""The suggestion store: what Atlas proposes, until the Owner answers (spec v2 section 15.2).

A suggestion is one exact change to one or two notes, a short title and one sentence of why. It
changes nothing. It lives in ``_system/suggestions/``, one JSON file each, which only aivault can
open (mode 0o700). Once it is applied the change journal (``changes.py``) holds the text, so the
record keeps only its titles.

Nothing here checks who asks: ``suggest_desk.py`` and the service do. The docstrings and
constants are the contract (pinned in ``test_pivot_contracts.py``).
"""

import json
import os
import re
import stat
import threading
from collections.abc import Generator
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from aiplatform.aivault import filing
from aiplatform.aivault.changes import Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout, notes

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
    """What it would do, such as ``Mark “Order air filters” done``."""
    did: str
    """The same once done, such as ``Marked “Order air filters” done``."""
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


_lock = threading.RLock()


def _private(fd: int) -> None:
    """Only the vault service may change an ancestor of a proposal."""
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise OSError


@contextmanager
def _suggestion_dir(root: Path, *, create: bool = False) -> Generator[int]:
    """Pin each directory, including the private system directory, before descending."""
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with _lock, ExitStack() as stack:
        vault = os.open(root, flags)
        stack.callback(os.close, vault)
        system = os.open(layout.SYSTEM, flags, dir_fd=vault)
        stack.callback(os.close, system)
        _private(system)
        if create:
            with suppress(FileExistsError):
                os.mkdir(FOLDER, mode=0o700, dir_fd=system)
                os.fsync(system)
        folder = os.open(FOLDER, flags, dir_fd=system)
        stack.callback(os.close, folder)
        _private(folder)
        if os.fstat(folder).st_mode & 0o077:
            raise OSError
        yield folder


def _single(info: os.stat_result) -> None:
    """Reject anything except a regular, service-owned file with a single name."""
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
        raise OSError


def _sync_bytes(fd: int, data: bytes) -> None:
    """Do not publish a partial record, including when a write stalls."""
    remaining = memoryview(data)
    while remaining:
        written = os.write(fd, remaining)
        if written <= 0:
            raise OSError
        remaining = remaining[written:]
    os.fsync(fd)


def _write_record(folder: int, suggestion_id: str, data: bytes) -> None:
    """Publish a complete synced record under the service lock."""
    name = f"{suggestion_id}.json"
    tmp = f".{suggestion_id}.tmp"
    with suppress(FileNotFoundError):
        _single(os.stat(name, dir_fd=folder, follow_symlinks=False))
    with suppress(FileNotFoundError):
        _single(os.stat(tmp, dir_fd=folder, follow_symlinks=False))
        os.unlink(tmp, dir_fd=folder)
    flags = os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW
    fd = os.open(tmp, flags, 0o600, dir_fd=folder)
    try:
        try:
            _sync_bytes(fd, data)
        finally:
            os.close(fd)
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
    except BaseException:
        with suppress(OSError):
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


def _validate_date(value: str) -> None:
    """Require an exact, whole-second UTC date with an explicit offset."""
    if (
        not value.endswith("+00:00")
        or datetime.fromisoformat(value).isoformat(timespec="seconds") != value
    ):
        raise ValueError


def _note_path(rel: object, cls: DataClass) -> str:
    """Check all proposal paths using the same rules as a real access."""
    if not isinstance(rel, str) or not rel.endswith(layout.NOTE_SUFFIX):
        raise ValueError
    layout.parts(rel, cls)
    return rel


def _edit_text(text: object) -> str | None:
    if text is None:
        return None
    if not isinstance(text, str) or len(text.encode()) > notes.MAX_NOTE_BYTES:
        raise ValueError
    return text


def _validate_edits(raw: object, cls: DataClass) -> tuple[Edit, ...]:
    """An exact list of at most two different note edits, or an empty retained history."""
    if not isinstance(raw, list) or len(raw) > 2:
        raise ValueError
    edits: list[Edit] = []
    for entry in raw:
        if not isinstance(entry, dict) or entry.keys() != {"rel", "before", "after"}:
            raise ValueError
        rel = _note_path(entry["rel"], cls)
        before, after = _edit_text(entry["before"]), _edit_text(entry["after"])
        if before == after:
            raise ValueError
        edits.append(Edit(rel, before, after))
    return tuple(edits)


def _check_move(kind: str, rel: str, edits: tuple[Edit, ...]) -> None:
    """Only a capture filed under its existing name may remove a note."""
    if not edits:  # Retained history no longer carries the journal text.
        return
    if kind != "note.file":
        if len(edits) != 1 or edits[0].after is None:
            raise ValueError
        # The approval covers the edits and the title, so the title must name the note changed.
        created = edits[0].before is None
        if created != (kind == "note.create") or (not created and edits[0].rel != rel):
            raise ValueError
        return
    # Match filing.filing_edits, including its order. The two distinct top-level
    # directories also prevent two edits to aliases of a single file name.
    added, removed = edits
    folder, name = rel.split("/")
    if (
        folder != "captures"
        or removed.rel != rel
        or removed.after is not None
        or added.before is not None
        or added.rel not in {f"{dest}/{name}" for dest in filing.FILE_FOLDERS.values()}
    ):
        raise ValueError


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject conflicting fields in either a record or one of its edits."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _fields(value: object) -> tuple[dict[str, str], object]:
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
    for field in text.values():
        field.encode("utf-8")
    return text, value["edits"]


def _suggestion(value: object) -> Suggestion:
    """Validate both on save and on read, before consuming any model-proposed content."""
    text, raw_edits = _fields(value)
    if not re.fullmatch(SUGGESTION_ID, text["id"]) or not re.fullmatch(
        r"[a-f0-9]{64}", text["digest"]
    ):
        raise ValueError
    _validate_date(text["at"])
    if text["moved"]:
        _validate_date(text["moved"])
    cls_val = {c.name.lower(): c for c in layout.CLASS_DIRS}.get(text["cls"])
    if cls_val is None or text["kind"] not in KINDS or text["state"] not in STATES:
        raise ValueError
    if len(text["why"]) > WHY_MAX:
        raise ValueError
    _note_path(text["rel"], cls_val)
    edits = _validate_edits(raw_edits, cls_val)
    _check_move(text["kind"], text["rel"], edits)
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


def _read_record(folder: int, suggestion_id: str) -> Suggestion:
    """Read the same bounded, name-bound record for both load and listing."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(f"{suggestion_id}.json", flags, dir_fd=folder)
    try:
        info = os.fstat(fd)
        _single(info)
        if info.st_size > MAX_RECORD_BYTES:
            raise ValueError
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(MAX_RECORD_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_RECORD_BYTES:
        raise ValueError
    suggestion = _suggestion(json.loads(data.decode("utf-8"), object_pairs_hook=_unique))
    if suggestion.id != suggestion_id:
        raise ValueError
    return suggestion


def _encode(suggestion: Suggestion) -> bytes:
    """Serialize only suggestions that the private reader accepts."""
    if not isinstance(suggestion.cls, DataClass) or not isinstance(suggestion.edits, tuple):
        raise ValueError
    record = _suggestion_record(suggestion)
    if _suggestion(record) != suggestion:
        raise ValueError
    encoded = json.dumps(record, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_RECORD_BYTES:
        raise ValueError
    return encoded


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
    try:
        encoded = _encode(suggestion)
        with _suggestion_dir(root, create=True) as folder:
            _write_record(folder, suggestion.id, encoded)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, KeyError):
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
            return _read_record(folder, suggestion_id)
    except FileNotFoundError:
        raise SuggestionError("That suggestion is gone.") from None
    except (OSError, ValueError, KeyError, RecursionError, OverflowError):
        raise SuggestionError("That suggestion can't be read.") from None


def every(root: Path) -> list[Suggestion]:
    """Every record that can be read, newest first. Others are left out; no folder gives ``[]``.

    Args:
        root: The vault root.

    Returns:
        The suggestions, note text included: the caller must not log it.
    """
    results: list[Suggestion] = []
    with suppress(OSError), _suggestion_dir(root) as folder:
        for name in sorted(os.listdir(folder), reverse=True):
            if not name.endswith(".json") or not re.fullmatch(SUGGESTION_ID, name[:-5]):
                continue
            with suppress(OSError, ValueError, KeyError, RecursionError, OverflowError):
                results.append(_read_record(folder, name[:-5]))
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
            os.fsync(folder)
    except FileNotFoundError:
        pass
    except OSError:
        raise SuggestionError("The suggestion couldn't be removed.") from None
