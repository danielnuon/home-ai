"""Voice: clean a chat reply for reading aloud."""

import re

_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u2028-\u202e\u2066-\u2069]")
_QUOTE = re.compile(r"^(?:>\s*)+")
_HEAD = re.compile(r"^#{1,6}\s+")
_ITEM = re.compile(r"^(?:[-*+]|\d{1,3}[.)])\s+")
_RULE = re.compile(r"^(?:[-*_]\s*){3,}$")
_LINK = re.compile(r"!?\[([^\[\]]{0,300})\]\([^()\s]{0,2000}\)")
_URL = re.compile(r"https?://\S+?(?=[.,;:!?)]*(?:\s|$))")
_EMPH = re.compile(r"(?<![\w*])([*_])(?=\S)([^*_]{1,300})(?<=\S)\1(?![\w*])")


def _inline(text: str) -> str:
    """Convert inline markdown to plain text."""
    text = _LINK.sub(r"\1", text)
    text = _URL.sub("a link", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = _EMPH.sub(r"\2", text)
    return " ".join(text.split())


def _flush(buffer: list[str], result: list[str]) -> None:
    """Append _inline(buffer) to result and clear the buffer."""
    if buffer:
        result.append(_inline(" ".join(buffer)))
        buffer.clear()


def _handle_code_block(lines: list[str], start: int) -> tuple[str, int]:
    """Handle a fenced code block starting at index start."""
    end = start
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("```"):
            end = i
            break
    else:
        end = len(lines) - 1
    return "Code is on screen.", end


def _handle_table(lines: list[str], start: int) -> tuple[str, int]:
    """Handle a table starting at index start."""
    end = start
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("|"):
            end = i
        else:
            break
    return "A table is on screen.", end


def _process_line(line: str, buffer: list[str], result: list[str], lines: list[str], i: int) -> int:
    """Process a single line and return the next index.

    Handles code blocks, tables, blockquotes, headings, and list items.
    """
    # Rule 1: code block
    if line.startswith("```"):
        _flush(buffer, result)
        text, skip_to = _handle_code_block(lines, i)
        result.append(text)
        return skip_to + 1

    # Rule 2: table
    if line.startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|"):
        _flush(buffer, result)
        text, skip_to = _handle_table(lines, i)
        result.append(text)
        return skip_to + 1

    # Rule 3: remove blockquote marker
    line = _QUOTE.sub("", line)

    # Rule 4: empty or rule
    if line == "" or _RULE.match(line):
        _flush(buffer, result)
        return i + 1

    # Rule 5: heading
    if _HEAD.match(line):
        _flush(buffer, result)
        buffer.append(_HEAD.sub("", line))
        _flush(buffer, result)
        return i + 1

    # Rule 6: list item
    if _ITEM.match(line):
        _flush(buffer, result)
        buffer.append(_ITEM.sub("", line))
        return i + 1

    # Rule 7: regular text
    buffer.append(line)
    return i + 1


def paragraphs(markdown: str) -> list[str]:
    """Split markdown into plain-text paragraphs for reading aloud."""
    result: list[str] = []
    buffer: list[str] = []
    lines = [_CONTROL.sub(" ", line).strip() for line in markdown.split("\n")]
    i = 0
    while i < len(lines):
        line = lines[i]
        i = _process_line(line, buffer, result, lines, i)

    _flush(buffer, result)
    return [r for r in result if r]
