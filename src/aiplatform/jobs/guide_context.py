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

    # Deduplicate identical title/content pairs, preserving first occurrence
    seen: set[tuple[str, str]] = set()
    unique: list[Mapping[str, str]] = []
    for hit in hits:
        pair = (hit["title"], hit["content"])
        if pair not in seen:
            seen.add(pair)
            unique.append(hit)

    # Build formatted passages and find longest prefix fitting budget
    formatted_passages: list[str] = []
    for hit in unique:
        passage = f"[{hit['title']}]\n{hit['content']}"
        formatted_passages.append(passage)

    if not formatted_passages:
        return ""

    # Find the longest prefix that fits within budget
    result_parts: list[str] = []
    total_len = 0
    for i, passage in enumerate(formatted_passages):
        if i == 0:
            # First passage has no separator before it
            if len(passage) > budget:
                return ""
            total_len = len(passage)
            result_parts.append(passage)
        else:
            # Subsequent passages need a blank line separator
            needed = 2 + len(passage)  # 2 for blank line separator + passage length
            if total_len + needed > budget:
                break
            total_len += needed
            result_parts.append(passage)

    return "\n\n".join(result_parts)
