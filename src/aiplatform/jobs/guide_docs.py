"""Guide documents: load approved public documents into a searchable library.

Provides ``load_passages`` to read approved files and ``GuideLibrary``
to index them and answer queries via Wayfinder search.
"""

import contextlib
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
    if not lines or lines[0] != "---":
        return text
    for i in range(1, len(lines)):
        if lines[i] == "---":
            return "\n".join(lines[i + 1 :])
    return text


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
        full_path = root / rel_path
        try:
            fd = os.open(str(full_path), os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
        except OSError:
            continue
        try:
            st = os.fstat(fd)
            if not stat_is_regular(st):
                os.close(fd)
                continue
            if st.st_size > MAX_DOC_BYTES:
                os.close(fd)
                continue
            raw = os.read(fd, MAX_DOC_BYTES + 1)
            os.close(fd)
            if len(raw) > MAX_DOC_BYTES:
                continue
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            with contextlib.suppress(OSError):
                os.close(fd)
            continue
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
        return wayfinder.search(self._index, search_query, k)
