"""Guide context: chunk an approved document into Wayfinder-compatible passages.

Provides ``passages`` to split an already-approved public document into
consecutive chunks of at most 500 Unicode characters, producing index
entries compatible with ``aiplatform.wayfinder.search``.
"""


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
