"""Voice: cut a chat reply into pieces to speak."""

import re

from aiplatform.voice import speech_text

MAX_CHUNK = 400
MAX_TOTAL = 6_000


def _fit(sentence: str) -> list[str]:
    """Split a sentence into parts that each fit within MAX_CHUNK characters.

    While the rest of the sentence is longer than MAX_CHUNK, cut at the larger of
    the last comma position + 1 or the last space position, or at MAX_CHUNK when
    that is 0 or less. Keep the stripped front as a part and continue with the
    stripped rest. Add the last rest unless it is empty.
    """
    parts: list[str] = []
    rest = sentence
    while len(rest) > MAX_CHUNK:
        comma_pos = rest.rfind(",", 0, MAX_CHUNK) + 1
        space_pos = rest.rfind(" ", 0, MAX_CHUNK + 1)
        cut = max(comma_pos, space_pos)
        if cut <= 0:
            cut = MAX_CHUNK
        front = rest[:cut].strip()
        if front:
            parts.append(front)
        rest = rest[cut:].strip()
    if rest:
        parts.append(rest)
    return parts


def _join_parts(parts: list[str]) -> list[str]:
    """Join parts into pieces at most MAX_CHUNK long."""
    result: list[str] = []
    current: list[str] = []
    for part in parts:
        if not part:
            continue
        if not current:
            current.append(part)
        else:
            candidate = current[-1] + " " + part
            if len(candidate) <= MAX_CHUNK:
                current[-1] = candidate
            else:
                result.extend(current)
                current = [part]
    result.extend(current)
    return result


def speech_chunks(markdown: str) -> tuple[str, ...]:
    """Cut a chat reply into pieces to speak.

    Splits the markdown into paragraphs, then into sentences, fits each sentence,
    and joins pieces while respecting MAX_CHUNK and MAX_TOTAL limits.
    """
    paragraphs = speech_text.paragraphs(markdown)
    all_pieces: list[str] = []
    total_length = 0

    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?])\s+", paragraph)
        fitted_parts: list[str] = []
        for sentence in sentences:
            fitted_parts.extend(_fit(sentence))

        pieces = _join_parts(fitted_parts)

        for piece in pieces:
            if total_length + len(piece) > MAX_TOTAL:
                all_pieces.append("The rest is on screen.")
                return tuple(all_pieces)
            all_pieces.append(piece)
            total_length += len(piece)

    return tuple(all_pieces)
