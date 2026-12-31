"""Guide documents: load approved public documents into a searchable library.

Provides ``load_passages`` to read approved files and ``GuideLibrary``
to index them and answer queries via Wayfinder search.
"""

import os
import re
import stat
import threading
from pathlib import Path

from aiplatform import wayfinder
from aiplatform.jobs import guide_context

APPROVED: tuple[tuple[str, str], ...] = (
    ("Build spec", "docs/spec/build-spec-v2.md"),
    ("Pivot plan", "docs/spec/pivot-plan.md"),
    ("Status", "docs/STATUS.md"),
    ("Infrastructure", "docs/INFRASTRUCTURE.md"),
    ("Onboarding", "docs/engineering/onboarding.md"),
)

MAX_DOC_BYTES = 1_000_000

_STOP_WORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "how",
        "does",
        "what",
        "this",
        "that",
        "with",
        "are",
        "can",
        "where",
        "who",
        "why",
        "you",
    }
)


def _strip_front_matter(text: str) -> str:
    """Remove a leading front-matter block delimited by ``---`` lines.

    If the text starts with ``---`` and a closing ``---`` is found, the
    block between them (inclusive) is removed.  Otherwise the original
    text is returned unchanged.

    Args:
        text: The raw document text.

    Returns:
        The text with the front-matter block removed, if present.
    """
    lines = text.split("\n")
    stripped_lines = [line.rstrip("\r") for line in lines]
    if not stripped_lines or stripped_lines[0] != "---":
        return text
    for i in range(1, len(stripped_lines)):
        if stripped_lines[i] == "---":
            return "\n".join(lines[i + 1 :])
    return text


def _read_file_bytes(fd: int) -> bytes | None:
    """Read file descriptor bytes to EOF, bounded by MAX_DOC_BYTES + 1.

    Reads in a loop up to MAX_DOC_BYTES + 1 total bytes.  Returns
    ``None`` if the file is over the limit or on any I/O error.

    Args:
        fd: An open file descriptor.

    Returns:
        The file bytes, or ``None`` if over-limit or an error occurred.
    """
    total = 0
    raw = bytearray()
    while True:
        remaining = MAX_DOC_BYTES + 1 - total
        if remaining <= 0:
            break
        try:
            chunk = os.read(fd, remaining)
        except OSError:
            return None
        if not chunk:
            break
        raw.extend(chunk)
        total += len(chunk)
        if total > MAX_DOC_BYTES:
            return None
    return bytes(raw)


def _open_path_with_nofollow(root: Path, rel_path: str) -> int | None:
    """Open a file path with O_NOFOLLOW on every component.

    Opens the root with O_DIRECTORY, then each directory component
    with dir_fd, and finally the file with O_NOFOLLOW.  Returns the
    file descriptor or None on any error.
    """
    fds: list[int] = []
    try:
        root_fd = os.open(
            str(root),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
        )
        fds.append(root_fd)
        dir_fd = root_fd
        parts = Path(rel_path).parts
        for part in parts[:-1]:
            dir_fd = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=dir_fd,
            )
            fds.append(dir_fd)
        fd = os.open(
            parts[-1],
            os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY,
            dir_fd=dir_fd,
        )
        return fd
    except OSError:
        return None
    finally:
        for extra_fd in reversed(fds):
            os.close(extra_fd)


def load_passages(root: Path) -> list[dict[str, str]]:
    """Load approved documents and return their indexed passages.

    For each approved file in *APPROVED* order, open it with
    ``O_NOFOLLOW | O_NONBLOCK``, accept only a regular file of at most
    ``MAX_DOC_BYTES`` in UTF-8, drop a front-matter block at the top,
    and add ``guide_context.passages(label, text)``.  A file that is
    missing or refused is skipped.

    Args:
        root: The root directory of the release.

    Returns:
        A list of passage dicts from all successfully loaded approved
        documents, in APPROVED order.
    """
    passages: list[dict[str, str]] = []
    for label, rel_path in APPROVED:
        fd = _open_path_with_nofollow(root, rel_path)
        if fd is None:
            continue
        try:
            st = os.fstat(fd)
            if not stat_is_regular(st):
                continue
            if st.st_nlink != 1:
                continue
            if st.st_size > MAX_DOC_BYTES:
                continue
            raw = _read_file_bytes(fd)
            if raw is None:
                continue
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        finally:
            os.close(fd)
        text = _strip_front_matter(text)
        if not text:
            continue
        for chunk in guide_context.passages(label, text):
            passages.append(chunk)
    return passages


def stat_is_regular(st: os.stat_result) -> bool:
    """Return True if *st* describes a regular file."""
    return stat.S_ISREG(st.st_mode)


class GuideLibrary:
    """A lazily-loaded, thread-safe guide document library.

    On the first call to :meth:`hits` the approved documents are loaded
    once under a lock and indexed with Wayfinder.  Subsequent calls use
    the cached index.
    """

    def __init__(self, root: Path) -> None:
        """Initialize the library with a release root path.

        Args:
            root: The root directory of the release.
        """
        self._root = root
        self._index: list[dict[str, str]] = []
        self._loaded = False
        self._lock = threading.Lock()

    def _load(self) -> None:
        """Load and index approved documents under the lock."""
        if self._loaded:
            return
        passages = load_passages(self._root)
        self._index = passages
        self._loaded = True

    def hits(self, query: str, k: int = 6) -> list[dict[str, str]]:
        """Search the guide library for *query* and return the top *k* hits.

        Loads the documents once on the first call under a lock, then
        ranks results with Wayfinder search.  Before searching, the query
        is tokenised to lowercase alphanumeric words of length >= 3,
        excluding common stop words.

        Args:
            query: The search query string.
            k: Maximum number of results to return.

        Returns:
            A list of passage dicts ranked by relevance.
        """
        with self._lock:
            self._load()

        words = re.findall(r"[a-z0-9]+", query.lower())
        words = [w for w in words if len(w) >= 3 and w not in _STOP_WORDS]
        if not words:
            return []

        search_query = " ".join(words)
        results = wayfinder.search(self._index, search_query, k)
        # Return independent dict copies so editing one cannot affect future calls
        return [dict(r) for r in results]
