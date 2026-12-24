"""Split a chat reply into speakable pieces."""

import re

MAX_CHUNK = 400
MAX_TOTAL = 6_000


def speech_chunks(markdown: str) -> tuple[str, ...]:
    """Turn *markdown* into a tuple of speakable text pieces.

    Cleaning steps:
    - Fenced code blocks become ``"Code is on screen."``.
    - Tables (two or more consecutive lines starting with ``|``) become
      ``"A table is on screen."``.
    - Links ``[words](address)`` become just *words*.
    - Bare ``http://`` or ``https://`` addresses become ``"a link"``.
    - Heading, list, quote, emphasis and inline-code markers are stripped
      but their words are kept.
    - Control characters are removed.

    Splitting:
    - Every paragraph or list item ends a piece of speech.
    - Sentences are joined up to ``MAX_CHUNK`` characters without crossing
      a paragraph boundary.
    - A sentence ends at ``.``, ``!`` or ``?`` followed by blank space.
    - An over-limit sentence splits at the last comma or space that fits,
      or at the limit when there is none.
    - After ``MAX_TOTAL`` characters at a piece boundary the remaining
      text is replaced with ``"The rest is on screen."``.

    Args:
        markdown: The raw markdown reply text.

    Returns:
        A tuple of speakable text pieces.
    """
    text = _clean(markdown)
    paragraphs = _split_paragraphs(text)
    pieces: list[str] = []
    total = 0

    for para in paragraphs:
        if not para.strip():
            continue
        sentences = _split_sentences(para)
        if not sentences:
            continue
        current = _join_sentences_to_chunk(sentences)
        if current.strip():
            pieces.append(current.strip())
            total += len(current.strip())

    # Check MAX_TOTAL: if total exceeds, truncate at piece boundary
    if total > MAX_TOTAL and pieces:
        pieces = _truncate_at_max_total(pieces, MAX_TOTAL)

    return tuple(pieces)


def _join_sentences_to_chunk(sentences: list[str]) -> str:
    """Join *sentences* into a single chunk up to MAX_CHUNK characters."""
    current = ""
    for sent in sentences:
        candidate = current + " " + sent if current.strip() else sent
        if len(candidate) > MAX_CHUNK:
            if current.strip():
                current = sent if len(sent) <= MAX_CHUNK else _split_long_sentence(sent)
            else:
                current = sent if len(sent) <= MAX_CHUNK else _split_long_sentence(sent)
        else:
            current = candidate
    return current


def _truncate_at_max_total(pieces: list[str], max_total: int) -> list[str]:
    """Truncate *pieces* so total length does not exceed *max_total*."""
    truncated: list[str] = []
    running = 0
    for p in pieces:
        if running + len(p) > max_total:
            break
        truncated.append(p)
        running += len(p)
    if running < max_total and pieces:
        truncated.append("The rest is on screen.")
    return truncated


def _clean(text: str) -> str:
    """Clean markdown markup from *text*."""
    # Remove control characters (keep newline, tab, carriage return for structure)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    # Fenced code blocks: ``` ... ```
    text = re.sub(r"```[\s\S]*?```", "Code is on screen.", text)

    # Tables: two or more consecutive lines starting with |
    text = _clean_tables(text)

    # Links [words](address) -> words
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)

    # Bare http/https URLs -> "a link"
    text = re.sub(r"https?://\S+", "a link", text)

    # Headings: # ... (at start of line)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)

    # Blockquotes: > ...
    text = re.sub(r"^>\s*", "", text, flags=re.MULTILINE)

    # List markers: -, *, + at start of line
    text = re.sub(r"^[\-\*\+]\s+", "", text, flags=re.MULTILINE)

    # Emphasis: **bold** or *italic*
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)

    # Inline code: `code`
    text = re.sub(r"`(.+?)`", r"\1", text)

    return text


def _clean_tables(text: str) -> str:
    """Replace table blocks (2+ consecutive | lines) with a placeholder."""
    lines = text.split("\n")
    cleaned_lines: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("|"):
            count = 1
            j = i + 1
            while j < len(lines) and lines[j].startswith("|"):
                count += 1
                j += 1
            if count >= 2:
                cleaned_lines.append("A table is on screen.")
                i = j
                continue
        cleaned_lines.append(lines[i])
        i += 1
    return "\n".join(cleaned_lines)


def _split_paragraphs(text: str) -> list[str]:
    """Split *text* into paragraphs and list items.

    Every paragraph or list item ends a piece of speech.
    """
    lines = text.split("\n")
    paragraphs: list[str] = []
    current: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append("\n".join(current))
                current = []
        elif re.match(r"^[\-\*\+]\s+", line):
            if current:
                paragraphs.append("\n".join(current))
                current = []
            current.append(line)
        else:
            current.append(line)

    if current:
        paragraphs.append("\n".join(current))

    return paragraphs


def _split_sentences(text: str) -> list[str]:
    """Split *text* into sentences.

    A sentence ends at '.', '!' or '?' followed by blank space (or end of text).
    """
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _split_long_sentence(sentence: str) -> str:
    """Split a *sentence* that exceeds MAX_CHUNK at the last comma or space that fits."""
    if len(sentence) <= MAX_CHUNK:
        return sentence

    best = MAX_CHUNK
    for i in range(MAX_CHUNK, 0, -1):
        if sentence[i] in (",", " "):
            best = i + 1
            break

    return sentence[:best].rstrip() if best <= MAX_CHUNK else sentence[:MAX_CHUNK].rstrip()
