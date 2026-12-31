"""Guide context: chunk an approved document into Wayfinder-compatible passages.

Provides ``passages`` to split an already-approved public document into
consecutive chunks of at most 500 Unicode characters, producing index
entries compatible with ``aiplatform.wayfinder.search``.
"""

from collections.abc import Iterable, Mapping


def passages(label: str, text: str) -> list[dict[str, str]]:
    """Split *text* into consecutive chunks of at most 500 characters.

    Each chunk is returned as a dict with keys ``path``, ``title``, and
    ``content``.  The ``path`` is the supplied *label*, the ``title`` is
    ``label #N`` (1-based), and ``content`` is the chunk itself.

    Args:
        label: The document label used as the index path and title prefix.
        text: The full document text to split.

    Returns:
        A list of index-entry dicts, one per chunk.  Returns an empty list
        when *text* is empty.

    Raises:
        ValueError: If *label* is empty.
    """
    if not label:
        raise ValueError("label must not be empty")
    if not text:
        return []

    chunks: list[dict[str, str]] = []
    start = 0
    chunk_num = 0
    while start < len(text):
        chunk_num += 1
        end = min(start + 500, len(text))
        chunk = text[start:end]
        chunks.append(
            {
                "path": label,
                "title": f"{label} #{chunk_num}",
                "content": chunk,
            }
        )
        start = end
    return chunks


def selected_passages(
    hits: Iterable[Mapping[str, str]], budget: int
) -> list[tuple[Mapping[str, str], str]]:
    """Select hits whose formatted passages fit within *budget*.

    Deduplicates identical (title, content) pairs, preserving first
    occurrence.  Each selected hit is paired with its formatted passage
    ``[title]`` + newline + ``content``.  Passages are separated by a
    blank line (two newlines).  Stops at the first passage that would
    exceed the budget.

    Args:
        hits: An iterable of passage dicts with ``title`` and ``content`` keys.
        budget: Maximum character budget for the output.

    Returns:
        A list of (hit, formatted_passage) pairs that fit within the budget.
        Returns an empty list if no passage fits or hits is empty.

    Raises:
        ValueError: If *budget* is negative.
    """
    if budget < 0:
        raise ValueError("budget must not be negative")

    # Deduplicate identical title/content pairs, preserving first occurrence
    seen: set[tuple[str, str]] = set()
    unique: list[Mapping[str, str]] = []
    for hit in hits:
        pair = (hit["title"], hit["content"])
        if pair not in seen:
            seen.add(pair)
            unique.append(hit)

    # Build formatted passages and find longest prefix fitting budget
    result: list[tuple[Mapping[str, str], str]] = []
    total_len = 0
    for i, hit in enumerate(unique):
        passage = f"[{hit['title']}]\n{hit['content']}"
        if i == 0:
            if len(passage) > budget:
                return []
            total_len = len(passage)
        else:
            needed = 2 + len(passage)
            if total_len + needed > budget:
                break
            total_len += needed
        result.append((hit, passage))

    return result


def guide_context(hits: Iterable[Mapping[str, str]], budget: int) -> str:
    """Build a bounded read-only guide context from ranked sources.

    Takes an iterable of approved passage dicts (with ``title`` and
    ``content`` keys), deduplicates identical pairs preserving first
    occurrence, and returns a formatted string of the longest prefix
    that fits within *budget* characters.  Each passage is rendered as
    ``[title]`` followed by newline and ``content`` with passages separated by a blank line.

    Args:
        hits: An iterable of passage dicts with ``title`` and ``content`` keys.
        budget: Maximum character budget for the output.

    Returns:
        A formatted string of passages fitting within the budget.
        Returns an empty string if no passage fits.

    Raises:
        ValueError: If *budget* is negative.
    """
    if budget < 0:
        raise ValueError("budget must not be negative")

    selected = selected_passages(hits, budget)
    if not selected:
        return ""
    formatted_passages = [passage for _, passage in selected]
    return "\n\n".join(formatted_passages)
