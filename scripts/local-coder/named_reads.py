"""Named-range selection helpers for source-text excerpts."""

_ERROR_BODY = "invalid anchor body"
_ALLOWED = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _()-:")


def _parse_anchor(raw: str) -> tuple[bool, str]:
    """Parse a slash-delimited anchor into (startswith, body).

    Args:
        raw: A string like ``/^def start(/`` or ``/    def move(/``.

    Returns:
        A tuple ``(startswith, body)`` where *startswith* is ``True``
        when the anchor begins with ``^``, and *body* is the literal
        text between the slashes.

    Raises:
        ValueError: When the body is empty, blank, or contains
            characters outside the allowed set.
    """
    if not raw.startswith("/") or not raw.endswith("/"):
        raise ValueError(_ERROR_BODY)
    body = raw[1:-1]
    if not body or body.strip() == "":
        raise ValueError(_ERROR_BODY)
    startswith = body.startswith("^")
    check_body = body[1:] if startswith else body
    if not check_body or check_body.strip() == "":
        raise ValueError(_ERROR_BODY)
    if not all(c in _ALLOWED for c in check_body):
        raise ValueError(_ERROR_BODY)
    return startswith, check_body


def _is_numeric(raw: str) -> bool:
    """Return True when *raw* is a 1-based numeric line specifier."""
    if not raw or not raw.isdigit():
        return False
    return 1 <= int(raw) <= 999999999


def _match_line(line: str, startswith: bool, body: str) -> bool:
    """Check if *line* matches the anchor pattern.

    Args:
        line: The line to check.
        startswith: When ``True`` match at the start of the line.
        body: The literal text to search for.

    Returns:
        ``True`` when the pattern matches.
    """
    if startswith:
        return line.startswith(body)
    return body in line


def _split_lines(text: str) -> list[str]:
    r"""Split *text* on LF, retaining LF in each line.

    A trailing LF creates no extra line.

    Args:
        text: The source string to split.

    Returns:
        A list of lines, each ending with ``\\n`` except possibly
        the last line when the source has no trailing LF.
    """
    lines: list[str] = []
    start = 0
    for i, c in enumerate(text):
        if c == "\n":
            lines.append(text[start : i + 1])
            start = i + 1
    if start < len(text):
        lines.append(text[start:])
    return lines


def _collect_range(
    lines: list[str],
    start_idx: int,
    end_startswith: bool,
    end_body: str,
) -> list[str]:
    """Collect lines from *start_idx* until an end match or EOF.

    The start line is always included.  When *end_body* is non-empty
    the first matching line after the start is also included and
    collection stops.  Otherwise all remaining lines are included.

    Args:
        lines: All lines from the source text.
        start_idx: Index of the start line.
        end_startswith: Whether the end pattern is a startswith match.
        end_body: The literal end body text (empty means no end).

    Returns:
        The list of selected lines.
    """
    result = [lines[start_idx]]
    if not end_body:
        result.extend(lines[start_idx + 1 :])
        return result
    for j in range(start_idx + 1, len(lines)):
        result.append(lines[j])
        if _match_line(lines[j], end_startswith, end_body):
            return result
    return result


def selected(text: str, first: str, last: str) -> str:
    """Return the concatenated lines matching a named range.

    *first* selects the start line: a 1-based decimal line number or a
    slash-delimited literal pattern.  *last* selects the end line: ``$``
    means end of file, or a slash-delimited literal pattern.

    Patterns starting with ``^`` match at the start of a line; otherwise
    they match as a substring anywhere on the line.  Only ASCII letters,
    digits, underscore, space, ``(``, ``)``, hyphen and colon are
    allowed inside the literal body.

    The start line is included in the result.  The end line is
    included only when *last* is a literal pattern (not ``$``).  If
    no end pattern is found, selection continues to EOF.  An ended
    range may restart from the next line.  A numeric start selects
    exactly one line.

    Args:
        text: The source string to scan.
        first: A 1-based decimal line number (``1``-``999999999``) or a
            slash-delimited literal such as ``/^def start(/``.
        last: ``$`` for end-of-file, or a slash-delimited literal such
            as ``/^def stop/``.

    Returns:
        The concatenated selected lines, or empty string when no
        start match is found.

    Raises:
        ValueError: When *first* or *last* contain invalid anchor
            bodies (empty, blank, or disallowed characters).
    """
    lines = _split_lines(text)
    start_literal = not _is_numeric(first)
    if start_literal:
        start_sw, start_body = _parse_anchor(first)
    if start_literal:
        end_literal = last != "$"
        if end_literal:
            end_sw, end_body = _parse_anchor(last)
        else:
            end_sw, end_body = False, ""
    else:
        end_sw, end_body = False, ""
    result_parts: list[str] = []
    i = 0
    while i < len(lines):
        if start_literal:
            matched = _match_line(lines[i], start_sw, start_body)
        else:
            matched = i == int(first) - 1
        if matched:
            if start_literal:
                collected = _collect_range(lines, i, end_sw, end_body)
                result_parts.extend(collected)
                i += len(collected)
            else:
                result_parts.append(lines[i])
                i += 1
        else:
            i += 1
    return "".join(result_parts)
