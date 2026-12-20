"""Wayfinder: docs index builder and search for the Platform Guide persona.

Provides ``build_index`` to scan a set of paths and produce a searchable
document index, and ``search`` to query that index with a relevance-k
ranking.

"""

from collections.abc import Sequence
from pathlib import Path


def build_index(paths: Sequence[str]) -> list[dict[str, str]]:
    """Build a search index from the files at *paths*.

    Each entry in the returned list is a dict with keys ``path``, ``title``,
    ``title`` (the file name without its extension) and ``content`` (the first 500
    characters of the file), in the order of *paths*.  Files that
    cannot be read are silently skipped.

    Args:
        paths: Filesystem paths to index.

    Returns:
        A list of index entry dicts.
    """
    index: list[dict[str, str]] = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as fh:
                file_content = fh.read(500)
        except (OSError, UnicodeDecodeError):
            continue
        title = Path(path).stem
        index.append(
            {
                "path": path,
                "title": title,
                "content": file_content,
            }
        )
    return index


def search(index: list[dict[str, str]], query: str, k: int) -> list[dict[str, str]]:
    """Search *index* for *query* and return the top *k* results.

    Results are sorted by a simple keyword overlap score (number of lowercased query
    tokens found in the entry's lowercased ``content``) in descending order; entries
    scoring 0 are left out.  Ties are
    broken by the entry's position in the original index.

    Args:
        index: The index produced by :func:`build_index`.
        query: A space-separated search query.
        k: Number of results to return (at most the index size).

    Returns:
        The top *k* matching index entry dicts.
    """
    tokens = query.lower().split()
    scored = []
    for i, entry in enumerate(index):
        score = sum(1 for t in tokens if t in entry["content"].lower())
        if score > 0:
            scored.append((score, i, entry))
    scored.sort(key=lambda x: (-x[0], x[1]))
    if k <= 0:
        return []
    return [entry for _, _, entry in scored[:k]]
