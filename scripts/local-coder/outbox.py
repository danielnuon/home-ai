"""Collects the Owner's decisions from Brain's outbox into the queue's work items (spec v2 9.3).

Brain can't write the queue's folder, so it leaves files in :data:`OUTBOX`
(``src/control_center/backends/outbox.py``). This runs as the Owner inside the queue supervisor.
Brain is reachable from the network and the queue is not, so every file is treated as outside
input: its name, type, size and content are checked, JSON is written again from the checked
values, and a request or a cancel already in a work item is never changed. Standard library only.

A work item is **internal**: its request is the Owner's private idea. Only requirements the Owner
approved as public may lead to a branch, because branches go to a public repository. Known limit:
someone who took over Brain could invent a request and approve it. That is accepted because a
change to a protected path never merges by itself and an install needs the Owner's passkey.

Queue tasks ob1-ob2 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import json
import os
import re
import shutil
import stat
from pathlib import Path

OUTBOX = "/var/aiplatform/requests"
"""Brain's outbox, made by install.sh as ``owner:aiportal 770``."""
KINDS = ("request.md", "approved.json", "cancelled.json")
"""What Brain may send; the part of the file name after the item id and a dot."""
ITEM_ID = r"[a-z0-9][a-z0-9-]{0,39}"
"""A work item id, matched with ``re.fullmatch``."""
MAX_REQUEST_CHARS = 16_000
"""The longest request."""
MAX_BYTES = 65_536
"""The most bytes read from one file: 16,000 characters of UTF-8 always fit."""
MAX_FILES = 50
"""The most files handled in one pass; the rest wait for the next."""


def _read_text(path: Path) -> str:
    """Read one outbox file safely.

    Opens the file with O_RDONLY | O_NOFOLLOW | O_NONBLOCK, verifies it is a
    regular file with a single hard link and at most MAX_BYTES bytes, reads at
    most MAX_BYTES + 1 bytes from the descriptor, and decodes strict UTF-8.

    Args:
        path: The file to read.

    Returns:
        The file content as a string.

    Raises:
        ValueError: If the file is not a regular file, has multiple links,
            is too large, or is not valid UTF-8.
    """
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("not a regular file")
        if st.st_nlink != 1:
            raise ValueError("has a second name")
        if st.st_size > MAX_BYTES:
            raise ValueError("too large")

        data = b""
        while True:
            chunk = os.read(fd, MAX_BYTES + 1 - len(data))
            if not chunk:
                break
            data += chunk
            if len(data) > MAX_BYTES:
                raise ValueError("too large")

        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("not UTF-8") from None
    finally:
        os.close(fd)


class _RepeatedKeyError(ValueError):
    """A JSON object names one key twice."""


def _no_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Convert key-value pairs to a dict, raising on duplicate keys.

    Args:
        pairs: A list of (key, value) tuples.

    Returns:
        A dict built from the pairs.

    Raises:
        _RepeatedKeyError: If a key appears more than once.
    """
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _RepeatedKeyError("repeated key")
        result[key] = value
    return result


def _checked_json(text: str, keys: frozenset[str]) -> str:
    """Parse and validate JSON, returning compact sorted form.

    Parses *text* as JSON using :func:`_no_repeats` as the object pairs hook.
    Validates that the result is a dict with exactly the given keys, that
    ``version`` is the integer 1, and that ``digest`` (when present in *keys*)
    is a lowercase hex string of length 64.

    Args:
        text: The JSON string to parse.
        keys: The exact set of allowed keys.

    Returns:
        Compact, sorted JSON followed by a newline.

    Raises:
        ValueError: If the JSON is invalid, has wrong fields, wrong version,
            or wrong digest.
    """
    try:
        value = json.loads(text, object_pairs_hook=_no_repeats)
    except _RepeatedKeyError:
        raise ValueError("repeated key") from None
    except (ValueError, RecursionError):  # Also Python's own limit on the digits of a number.
        raise ValueError("not valid JSON") from None

    if not isinstance(value, dict) or set(value.keys()) != keys:
        raise ValueError("wrong fields")

    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError("wrong version")

    if "digest" in keys:
        digest = value["digest"]
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("wrong digest")

    return json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"


def read_checked(path: Path, kind: str) -> str:
    """One outbox file's content, checked and in the form to store.

    Opens with ``O_RDONLY | O_NOFOLLOW | O_NONBLOCK`` and checks the open file with ``os.fstat``:
    a regular file with one link (a second name could be someone else's file) and at most
    :data:`MAX_BYTES` bytes. Reads at most
    ``MAX_BYTES + 1`` bytes from that descriptor, so a file that grows is caught too, and decodes
    strict UTF-8.

    - ``request.md``: not blank, at most :data:`MAX_REQUEST_CHARS` characters, no NUL. Returned
      unchanged.
    - ``approved.json``: an object with exactly ``version`` (the integer 1, not ``True``) and
      ``digest`` (64 lowercase hex digits). Returned as compact JSON with sorted keys and a
      newline.
    - ``cancelled.json``: an object with exactly ``version``, as above.

    A repeated JSON key is refused.

    Args:
        path: The file.
        kind: One of :data:`KINDS`.

    Returns:
        The text to store.

    Raises:
        ValueError: Any check failed, or ``kind`` is unknown. The message says which check in a
            few fixed words and never holds the content, not even one byte of it: a
            ``UnicodeDecodeError`` or ``JSONDecodeError`` is raised again as a plain ValueError
            ``from None``.
        OSError: The file can't be opened or read (a symbolic link is an ``OSError``).
    """  # noqa: DOC502, DOC503
    if kind not in KINDS:
        raise ValueError("unknown kind")
    text = _read_text(path)
    if kind == "request.md":
        if not text.strip():
            raise ValueError("blank")
        if len(text) > MAX_REQUEST_CHARS:
            raise ValueError("too long")
        if "\x00" in text:
            raise ValueError("holds a NUL")
        return text
    if kind == "approved.json":
        return _checked_json(text, frozenset(["version", "digest"]))
    return _checked_json(text, frozenset(["version"]))


def _write_new(path: Path, text: str) -> None:
    """Write a file that must not exist yet, down to the disk."""
    handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(handle, "wb") as out:
        out.write(text.encode("utf-8"))
        out.flush()
        os.fsync(out.fileno())


def _is_folder(path: Path) -> bool:
    """Whether ``path`` is a real folder and no symbolic link."""
    return stat.S_ISDIR(os.lstat(path).st_mode)


def _store_request(work: Path, item: str, text: str) -> None:
    """Make ``work/<item>`` with its request in one step, so no half item is ever seen."""
    made = work / f".new-{item}"
    if os.path.lexists(made):  # Left by a crash.
        if _is_folder(made):
            shutil.rmtree(made)
        else:
            made.unlink()
    made.mkdir(mode=0o700)
    _write_new(made / "request.md", text)
    made.rename(work / item)


def _store_decision(folder: Path, kind: str, text: str) -> bool:
    """Put an approval or a cancel in its work item; False when it is there already."""
    target = folder / kind
    if os.path.lexists(target):
        if kind == "cancelled.json":
            return False
        try:
            if _read_text(target) == text:
                return False
        except (OSError, ValueError):
            pass  # Not a file we wrote: the good approval replaces it.
    made = folder / f".new-{kind}"
    made.unlink(missing_ok=True)
    _write_new(made, text)
    made.replace(target)
    return True


def _stored(work: Path, item: str, kind: str, text: str) -> str:
    """Put a checked text where it belongs; the line without its item."""
    folder = work / item
    there = os.path.lexists(folder)
    if there and not _is_folder(folder):
        return f"refused {kind} (bad work folder)"
    if kind == "request.md":
        if not there:
            work.mkdir(parents=True, exist_ok=True)
            _store_request(work, item, text)
        new = not there
    elif there:
        new = _store_decision(folder, kind, text)
    else:
        return f"refused {kind} (no such work item)"
    return f"took {kind}" if new else f"ignored {kind} (already there)"


def _handle(path: Path, work: Path, item: str, kind: str) -> str:
    """Check and store one outbox file; the line without its item.

    Args:
        path: The outbox file.
        work: The queue's ``work`` folder.
        item: The work item id, already checked.
        kind: One of :data:`KINDS`.

    Returns:
        What happened. It starts with ``"failed"`` when the file has to stay for the next pass.
    """
    try:
        text = read_checked(path, kind)
    except ValueError as error:
        return f"refused {kind} ({error})"
    except OSError:
        return f"refused {kind} (unreadable)"
    try:
        return _stored(work, item, kind, text)
    except OSError:
        return f"failed {kind}, will try again"


def _removed(path: Path) -> bool:
    """Remove an outbox file or an empty folder; False when it can't be removed."""
    try:
        if _is_folder(path):
            path.rmdir()
        else:
            path.unlink()
    except OSError:
        return False
    return True


def _order(name: str) -> tuple[int, str]:
    """Requests first, then approvals, then cancels, then unknown names."""
    item, _dot, kind = name.partition(".")
    known = kind in KINDS and re.fullmatch(ITEM_ID, item) is not None
    return (KINDS.index(kind) if known else len(KINDS), name)


def collect(outbox: Path, work: Path) -> list[str]:
    """Move the waiting decisions into ``work/<item>/`` and say what happened, one line each.

    Skips names starting with ``.`` and handles at most :data:`MAX_FILES`: every request first, then
    approvals, then cancels, then unknown names, each group in sorted order. So a request that was
    confirmed and then cancelled before this ran is stored together with its cancel. A name is
    ``<item>.<kind>``, split at its first dot. For each:

    1. A bad item id or unknown kind: ``"refused: unknown file name"`` (the name itself is not
       repeated).
    2. :func:`read_checked`; a ``ValueError`` gives ``f"{item}: refused {kind} ({message})"`` and
       an ``OSError`` gives ``f"{item}: refused {kind} (unreadable)"``.
    3. ``work/<item>`` that is a symbolic link or not a folder:
       ``f"{item}: refused {kind} (bad work folder)"``.
    4. A request: when ``work/<item>`` exists, ``f"{item}: ignored {kind} (already there)"``.
       Otherwise it is written into a new folder ``work/.new-<item>`` and that folder is renamed
       to ``work/<item>``, so a work item never exists without its request. A leftover
       ``.new-<item>`` from a crash is removed first.
    5. Another kind: no ``work/<item>`` gives ``f"{item}: refused {kind} (no such work item)"``;
       an existing ``work/<item>/<kind>`` that is a cancel, or an approval with the same text,
       gives ``f"{item}: ignored {kind} (already there)"``. Otherwise the text is written to a
       temporary name in that folder and moved to its final name with ``os.replace``. So an
       approval of changed requirements replaces the older one; the reader compares the digest
       with the current ``requirements.md``.
    6. Stored: ``f"{item}: took {kind}"``.

    The outbox file is removed after every outcome above (an empty folder with ``os.rmdir``), so a
    bad one can't be read for ever. When the removal fails, the line
    ``f"{item}: could not remove {kind}"`` (``"could not remove a file"`` for a bad name) is added
    and the pass goes on with the next file.
    When storing fails with an ``OSError`` the file stays for the next pass and the line is
    ``f"{item}: failed {kind}, will try again"``. A missing ``outbox`` folder gives ``[]``.
    ``work`` is created when missing.

    Args:
        outbox: Brain's outbox folder.
        work: The queue's ``work`` folder.

    Returns:
        One line per file handled, for the queue's log.
    """
    try:
        names = [name for name in os.listdir(outbox) if not name.startswith(".")]
    except FileNotFoundError:
        return []
    lines: list[str] = []
    for name in sorted(names, key=_order)[:MAX_FILES]:
        path = outbox / name
        if _order(name)[0] == len(KINDS):
            lines.append("refused: unknown file name")
            if not _removed(path):
                lines.append("could not remove a file")
            continue
        item, _dot, kind = name.partition(".")
        done = _handle(path, work, item, kind)
        lines.append(f"{item}: {done}")
        if not done.startswith("failed") and not _removed(path):
            lines.append(f"{item}: could not remove {kind}")
    return lines
