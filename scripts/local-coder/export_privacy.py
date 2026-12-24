"""Keeps private jobs' words out of the queue's export to Brain (spec v2 §4.1, §8.4).

``task_queue.export_view`` writes ``queue.json`` for Brain's Jobs page. Brain only hid a
restricted job's title, notes and id on screen, but the file itself carried them. These helpers
let the export leave a private job's words out and replace its id, everywhere it appears (its
own entry, other tasks' dependencies and waiting reasons, events, review lists), with a stable
neutral id that cannot be guessed from the real one. A job is private when its data class is
not ``public``, when it was ever private, or when it depends on a private or unknown job; an
id the queue has no record of is treated as private too, so every rule fails closed. This
covers ``queue.json`` only: public jobs' timelines (``runs/``) go through the scrubber, not
these helpers. Queue tasks xp1a, xp1b and xp2 write the bodies; the docstrings, signatures and
constants are pinned in ``tests/aiplatform/test_factory_contracts.py``.
"""

import hashlib
import hmac
import os
import secrets
import stat
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

PRIVATE_TITLE = "Private task"
"""The title Brain gets for a private job, and the replacement for a private title in text."""
PRIVATE_PREFIX = "private-"
"""Start of every neutral id."""
NEUTRAL_HEX = 12
"""Hex characters of the keyed hash in a neutral id."""
SALT_FILE = ".export-salt"
"""The queue folder's secret key for neutral ids: 32 random bytes, mode 600, made once."""
SALT_BYTES = 32
"""Length of the key."""
MIN_TITLE_REDACT = 8
"""Private titles shorter than this are not searched for in free text (too common to match)."""
MIN_CUT = 6
"""Shortest end-of-text prefix of a private word that :func:`redact` still replaces (stored
notes and titles are cut, so a word can end mid-way)."""
WORD_CHARS = "A-Za-z0-9_"
"""Characters that may not touch a matched word (``-`` is a boundary, so ``review-<id>`` and
``<id>-1.log`` are caught)."""


def is_private(task: Mapping[str, Any]) -> bool:
    """Whether this job's own record says Brain may not see its words.

    True when ``task.get("data_class")`` is not exactly ``"public"`` (a missing key, ``None``,
    ``"Public"`` or ``"unknown"`` is private), or when ``task.get("was_private")`` is true (a
    job once queued as private stays private after it is re-queued as public, because its
    history and events hold its old words).

    Args:
        task: A queue task record.

    Returns:
        Whether the task is private.
    """
    return task.get("data_class") != "public" or bool(task.get("was_private"))


def private_ids(tasks: Iterable[Mapping[str, Any]]) -> set[str]:
    """The ids of every private task, following dependencies.

    Starts from the tasks :func:`is_private` accepts, then repeatedly adds any task whose
    ``depends_on`` names a private id or an id with no task record (it starts from that
    branch, so its words may carry the other job's), and any task a private task's
    ``replaced_by`` names (a replacement is often named after the job it replaces), until
    nothing changes.

    Args:
        tasks: Every task record.

    Returns:
        The private ids.
    """
    task_map = {t["id"]: t for t in tasks}

    def _has_private_dep(tid: str, t: Mapping[str, Any]) -> bool:
        """Whether tid depends on a private or unknown id."""
        return any(dep not in task_map or dep in private for dep in t.get("depends_on") or [])

    def _is_replaced_by_private(tid: str) -> bool:
        """Whether tid is named in a private task's replaced_by."""
        return any(
            ptid in private and tid in (pt.get("replaced_by") or [])
            for ptid, pt in task_map.items()
        )

    private = {t["id"] for t in task_map.values() if is_private(t)}
    changed = True
    while changed:
        changed = False
        new_private = set()
        for tid, t in task_map.items():
            if tid in private:
                continue
            if _has_private_dep(tid, t) or _is_replaced_by_private(tid):
                new_private.add(tid)
        if new_private - private:
            private |= new_private
            changed = True
    return private


def load_salt(root: Path) -> bytes:
    """The queue's neutral-id key from ``root / SALT_FILE``, made on first use.

    Reads with ``O_RDONLY | O_NOFOLLOW | O_NONBLOCK`` (a FIFO must not hang the queue) and
    ``os.fstat``: the file must be a regular file owned by ``os.getuid()``, with no group or
    other permission bits (``st_mode & 0o077 == 0``) and exactly :data:`SALT_BYTES` bytes.
    When it does not exist, writes ``secrets.token_bytes(SALT_BYTES)`` to a temporary file in
    ``root`` (``O_CREAT | O_EXCL | O_NOFOLLOW``, mode 600, name starting ``.export-salt.tmp.``),
    ``os.link``s it to ``SALT_FILE`` and removes the temporary name, so a crash never leaves a
    short key in place. If the link fails because the file appeared (``FileExistsError``),
    reads that one.

    Args:
        root: The queue folder.

    Returns:
        The key.

    Raises:
        OSError: The file is a symlink, not a regular file, owned by someone else, readable by
            others, the wrong size, unreadable, or ``root`` is missing. The message names the
            problem, never the bytes. The export is then skipped and the old file removed.
    """
    salt_path = root / SALT_FILE
    if not salt_path.exists():
        tmp_name = secrets.token_hex(8)
        tmp_path = root / f".export-salt.tmp.{tmp_name}"
        fd = os.open(str(tmp_path), os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
        try:
            data = secrets.token_bytes(SALT_BYTES)
            written = 0
            while written < SALT_BYTES:
                os.lseek(fd, written, os.SEEK_SET)
                n = os.write(fd, data[written:])
                written += n
            os.link(str(tmp_path), str(salt_path))
        except FileExistsError:
            pass
        except OSError:
            raise
        finally:
            tmp_path.unlink(missing_ok=True)
            os.close(fd)
    fd = os.open(str(salt_path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        return _read_salt(fd)
    finally:
        os.close(fd)


def _read_salt(fd: int) -> bytes:
    """Read and validate the salt file descriptor."""
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        raise OSError("not a regular file") from None
    if st.st_uid != os.getuid():
        raise OSError("wrong owner")
    if st.st_mode & 0o077 != 0:
        raise OSError("readable by others")
    if st.st_size != SALT_BYTES:
        raise OSError("wrong size")
    data = b""
    while len(data) < SALT_BYTES:
        chunk = os.read(fd, SALT_BYTES - len(data))
        if not chunk:
            break
        data += chunk
    if len(data) != SALT_BYTES:
        raise OSError("wrong size")
    return data


def neutral_id(task_id: str, salt: bytes) -> str:
    """The stable neutral id for a private task.

    ``PRIVATE_PREFIX + hmac.new(salt, task_id.encode(), hashlib.sha256)
    .hexdigest()[:NEUTRAL_HEX]``.

    Args:
        task_id: The real task id.
        salt: From :func:`load_salt`.

    Returns:
        The neutral id.
    """
    return (
        PRIVATE_PREFIX + hmac.new(salt, task_id.encode(), hashlib.sha256).hexdigest()[:NEUTRAL_HEX]
    )


def export_id(task_id: str, known: Mapping[str, Any], private: set[str], salt: bytes) -> str:
    """The id Brain gets for ``task_id``: itself if known and public, else its neutral id.

    Args:
        task_id: Any id the export mentions (a task's, a dependency's, an event's).
        known: Task records by id.
        private: From :func:`private_ids`.
        salt: From :func:`load_salt`.

    Returns:
        ``task_id`` when it is a key of ``known`` and not in ``private``, else
        :func:`neutral_id`.
    """
    if task_id in known and task_id not in private:
        return task_id
    return neutral_id(task_id, salt)


def private_words(
    tasks: Iterable[Mapping[str, Any]], private: set[str], salt: bytes
) -> dict[str, str]:
    """What to replace in exported text, keyed by the lowercased word.

    Keys are folded with ``run_export.plain`` and then lowercased. Every id in ``private``
    maps to :func:`neutral_id`. Then each private task's ``title``, stripped, maps to
    :data:`PRIVATE_TITLE` when it has at least :data:`MIN_TITLE_REDACT` characters, does not
    equal (ignoring case) any task's id, and does not equal (ignoring case) any public task's
    title. An id always wins over a title.

    Args:
        tasks: Every task record.
        private: From :func:`private_ids`.
        salt: From :func:`load_salt`.

    Returns:
        Folded, lowercased word mapped to its replacement.
    """
    import run_export

    records = list(tasks)

    # Collect all task ids and public titles for filtering
    all_ids = {t["id"] for t in records}
    public_titles = {
        t["title"].strip().lower()
        for t in records
        if t["id"] not in private and t.get("data_class") == "public" and t.get("title")
    }

    words: dict[str, str] = {}

    # Map each private id to its neutral id
    for pid in private:
        neutral = neutral_id(pid, salt)
        words[run_export.plain(pid).lower()] = neutral

    # Map private task titles to PRIVATE_TITLE
    for t in records:
        tid = t["id"]
        if tid not in private:
            continue
        title = t.get("title", "")
        if not title:
            continue
        stripped = title.strip()
        if len(stripped) < MIN_TITLE_REDACT:
            continue
        stripped_lower = stripped.lower()
        # Title must not equal any task's id (ignoring case)
        if stripped_lower in {i.lower() for i in all_ids}:
            continue
        # Title must not equal any public task's title (ignoring case)
        if stripped_lower in public_titles:
            continue
        folded = run_export.plain(stripped).lower()
        if len(folded) < MIN_TITLE_REDACT:
            continue
        # An id always wins over a title
        if folded in words:
            continue
        words[folded] = PRIVATE_TITLE

    return words


def redact(text: str, words: Mapping[str, str]) -> str:
    """``text`` with every private word replaced, in one pass.

    First folds the text with ``run_export.plain`` (NFKC; control and invisible format
    characters removed, so one inside a word cannot hide it). Then one ``re.sub`` with a single
    alternation of all words, longest first, case-insensitive, replaces each match with
    ``words.get(match.lower(), PRIVATE_TITLE)`` (case folding can match a character whose
    ``lower()`` differs, such as the long s; the fallback still hides it, never raises). A
    word must not be preceded by a :data:`WORD_CHARS` character; an id (a word whose
    replacement is not :data:`PRIVATE_TITLE`) must not be followed by one either, so ``fin1``
    does not change ``fin10`` but does change ``fin1-tax`` (over-redacting is the safe side); a
    title needs no end boundary. Finally, when the text ends with a prefix of a word at least
    :data:`MIN_CUT` characters long that starts at a boundary, that prefix is replaced too
    (stored notes are cut). Apply it to the raw text before any length cap.

    Args:
        text: Any exported text.
        words: From :func:`private_words`.

    Returns:
        The redacted text.
    """
    import re

    import run_export

    text = run_export.plain(text)

    if not words:
        return text

    # Sort words longest first
    sorted_words = sorted(words.keys(), key=len, reverse=True)

    # Build alternation pattern
    word_char_re = re.compile(f"[{WORD_CHARS}]")
    parts = []
    for word in sorted_words:
        prefix = f"(?<![{WORD_CHARS}])"
        suffix = f"(?![{WORD_CHARS}])" if words[word] != PRIVATE_TITLE else ""
        parts.append(prefix + re.escape(word) + suffix)

    pattern = re.compile("|".join(parts), re.IGNORECASE)

    def _replace(m: re.Match[str]) -> str:
        return words.get(m.group(0).lower(), PRIVATE_TITLE)

    text = pattern.sub(_replace, text)

    # Cut rule: for each word, longest first, check if text ends with a prefix
    for word in sorted_words:
        replacement = words[word]
        for plen in range(len(word) - 1, MIN_CUT - 1, -1):
            prefix = word[:plen]
            if not text.lower().endswith(prefix):
                continue
            start = len(text) - plen
            if start > 0 and word_char_re.match(text[start - 1]):
                continue
            text = text[:start] + replacement
            break

    return text


def redact_lines(text: str, words: Mapping[str, str]) -> str:
    r"""Hand-written prose with every line that names a private word left out.

    A line is dropped when ``redact(line, words) != run_export.plain(line)`` (so folding
    alone, such as an ellipsis or a non-breaking space, never drops a line); the other lines
    are kept as they are, joined with ``"\n"``. Used for review lists, where a sentence
    around an id can say as much as the id.

    Args:
        text: The prose.
        words: From :func:`private_words`.

    Returns:
        The remaining lines.
    """
    import run_export

    lines = text.split("\n")
    result = []
    for line in lines:
        redacted = redact(line, words)
        if redacted != run_export.plain(line):
            continue
        result.append(line)
    return "\n".join(result)
