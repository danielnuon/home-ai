"""The slop check: a small deterministic rule set over Python source (17.18; slice 11.6).

Flags narration phrases in comments, comments that only repeat the next line's identifiers,
``TODO``s without an id, broad exception handlers that swallow errors, and functions that only
forward to another call. These are heuristics: findings go to Sorter and Redline, who rule on
each in ``review.md``; they never fail G5a. Source is parsed with ``tokenize`` and ``ast`` only,
never imported or run, so a hostile file can at worst be reported as unparseable.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from aiplatform.development._stub import not_written

RULES: tuple[str, ...] = (
    "narration",
    "restating-comment",
    "todo-without-id",
    "broad-except",
    "forwarding-wrapper",
)
"""Every rule name a ``Finding`` can carry, in report order for findings on one line."""

NARRATION: tuple[str, ...] = (
    "this function",
    "this method",
    "this class",
    "this code",
    "the following code",
    "here we",
    "now we",
    "we now",
    "first we",
    "next we",
    "then we",
    "simply",
    "basically",
)
"""Comment phrases that narrate instead of explaining why (lower-case, matched as substrings)."""

TODO_MARK = re.compile(r"\b(?:TODO|FIXME|XXX|HACK)\b")
"""A work marker in a comment."""

TODO_WITH_ID = re.compile(r"\b(?:TODO|FIXME|XXX|HACK)\((?:[A-Z][A-Z0-9]*-\d+|#\d+)\)")
"""A marker with its tracking id, such as ``TODO(WI-12)`` or ``FIXME(#40)``."""

STOPWORDS: frozenset[str] = frozenset(
    {"the", "and", "for", "from", "into", "with", "then", "set", "get", "call", "return", "new"}
)
"""Words a restating comment may add without saying anything the next line does not."""

BROAD: frozenset[str] = frozenset({"Exception", "BaseException"})
"""Exception names that count as broad in an ``except`` clause (bare ``except:`` is broad too)."""


@dataclass(frozen=True)
class Finding:
    """One slop-check finding: the rule, the 1-based line and the offending text, stripped."""

    rule: str
    line: int
    text: str


def comments(source: str) -> list[tuple[int, str]]:
    """Every ``#`` comment in ``source`` as ``(line, text)``, in order.

    Uses ``tokenize``, so a ``#`` inside a string is not a comment. ``text`` is the comment
    without its leading ``#`` characters and surrounding whitespace; an empty comment is left
    out. A shebang or encoding line counts like any other comment.

    Args:
        source: Python source text.

    Returns:
        The comments.

    Raises:
        ValueError: ``source`` cannot be tokenized: ``tokenize.TokenError``, ``SyntaxError``
            (including ``IndentationError``) and ``RecursionError`` all become this, with a
            message that starts ``"does not parse"``.
    """
    import io
    import tokenize

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError, RecursionError) as exc:
        raise ValueError(f"does not parse: {exc}") from exc

    result: list[tuple[int, str]] = []
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            text = tok.string.lstrip("#")  # strip all leading # characters
            text = text.strip()
            if text:
                result.append((tok.start[0], text))
    return result


def narration(source: str) -> list[Finding]:
    """A ``narration`` finding for each comment containing a ``NARRATION`` phrase.

    Matching is case-insensitive and on whole words: ``"simply"`` matches ``"Simply call"`` but
    not ``"simplify"``. One finding per comment, however many phrases it holds; ``text`` is the
    comment text from ``comments``.

    Args:
        source: Python source text.

    Returns:
        The findings, in line order.

    Raises:
        ValueError: As ``comments``.
    """
    findings: list[Finding] = []
    for line, text in comments(source):
        text_lower = text.lower()
        for phrase in NARRATION:
            words = phrase.split()
            pattern = r"\b" + r"\s+\b".join(words) + r"\b"
            if re.search(pattern, text_lower):
                findings.append(Finding(rule="narration", line=line, text=text))
                break
    return findings


def _extract_comment_words(text: str) -> set[str]:
    """Extract words from a comment text, filtering stopwords and short words."""
    words = re.findall(r"[A-Za-z0-9]+", text)
    words = [w.lower() for w in words if len(w) >= 3]
    return {w for w in words if w not in STOPWORDS}


def _extract_line_words(text: str) -> set[str]:
    """Extract words from a code line by splitting identifiers on _ and camelCase."""
    identifiers = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)
    words: list[str] = []
    for ident in identifiers:
        parts = ident.split("_")
        for part in parts:
            sub = re.sub(r"([a-z])([A-Z])", r"\1_\2", part)
            words.extend(sub.lower().split("_"))
    return {w for w in words if len(w) >= 3}


def _is_alone_on_line(line: str, hash_pos: int) -> bool:
    """Return True if the comment is the only thing on its line."""
    return hash_pos == 0 or not line[:hash_pos].strip()


def _find_next_code_line(
    comment_line: int, comment_lines: set[int], lines: list[str]
) -> str | None:
    """Find the first non-blank, non-comment line after comment_line."""
    for i in range(comment_line, len(lines)):
        if i + 1 in comment_lines:
            continue
        if lines[i].strip():
            return lines[i]
    return None


def restating_comments(source: str) -> list[Finding]:
    """A ``restating-comment`` finding for a comment that only repeats the next code line.

    Only a comment alone on its line counts. The next code line is the first later line that
    is neither blank nor a comment. The comment's words are its runs of ASCII letters and
    digits, lower-cased, of length 3 or more, minus ``STOPWORDS``; the line's words are the same
    taken from its identifiers split on ``_`` and on lower-to-upper case changes. The comment
    restates when it has at least 2 words and every one of them is among the line's words.

    Args:
        source: Python source text.

    Returns:
        The findings, in line order; ``line`` and ``text`` are the comment's.

    Raises:
        ValueError: As ``comments``.
    """  # noqa: DOC502 raised by the body queue task sc3 writes
    try:
        all_comments = comments(source)
    except ValueError:
        raise

    comment_lines = {line for line, _ in all_comments}
    lines = source.splitlines()

    findings: list[Finding] = []
    for comment_line, comment_text in all_comments:
        line = lines[comment_line - 1]
        hash_pos = line.find("#")
        if not _is_alone_on_line(line, hash_pos):
            continue

        next_code_line = _find_next_code_line(comment_line, comment_lines, lines)
        if next_code_line is None:
            continue

        comment_words = _extract_comment_words(comment_text)
        if len(comment_words) < 2:
            continue

        line_words = _extract_line_words(next_code_line)
        if comment_words.issubset(line_words):
            findings.append(Finding("restating-comment", comment_line, comment_text))

    return findings


def todos_without_id(source: str) -> list[Finding]:
    """A ``todo-without-id`` finding for each comment with a ``TODO_MARK`` not in ``TODO_WITH_ID``.

    A comment with several markers gives one finding if any marker lacks its id. Markers in
    strings and docstrings are not comments and are not checked.

    Args:
        source: Python source text.

    Returns:
        The findings, in line order.

    Raises:
        ValueError: As ``comments``.
    """
    all_comments = comments(source)
    findings: list[Finding] = []
    for line_no, text in all_comments:
        markers = list(TODO_MARK.finditer(text))
        if not markers:
            continue
        for m in markers:
            rest = text[m.end() :]
            id_match = re.match(r"\s*\(([^)]+)\)", rest)
            if not id_match:
                findings.append(Finding("todo-without-id", line_no, text))
                break
            full = m.group() + "(" + id_match.group(1) + ")"
            if not TODO_WITH_ID.fullmatch(full):
                findings.append(Finding("todo-without-id", line_no, text))
                break
    return findings


def broad_excepts(source: str) -> list[Finding]:
    """A ``broad-except`` finding for each handler that catches broadly and does not re-raise.

    Broad means a bare ``except:``, or a name in ``BROAD`` (plain or as ``builtins.X``) alone or
    in a tuple. A handler re-raises when its body, outside nested function and class
    definitions, contains a ``raise`` statement. ``line`` is the ``except`` line and ``text`` is
    that line of source, stripped.

    Args:
        source: Python source text.

    Returns:
        The findings, in line order.

    Raises:
        ValueError: ``source`` does not parse with ``ast``: ``SyntaxError``, ``ValueError``
            (null bytes), ``RecursionError`` and ``MemoryError`` all become this, with a message
            that starts ``"does not parse"``.
    """  # noqa: DOC502 raised by the body queue task sc5 writes
    _ = source
    not_written("sc5")


def forwarding_wrappers(source: str) -> list[Finding]:
    """A ``forwarding-wrapper`` finding for each function that only forwards its arguments.

    Applies to ``def`` and ``async def`` at any depth, without decorators. Ignoring a leading
    docstring, the body must be one statement: ``return <call>`` or a bare ``<call>``
    (``await <call>`` for async). The call's positional arguments must be exactly the function's
    positional parameters in order, excluding a first ``self`` or ``cls``, with no keyword
    arguments, starred arguments or other expressions; a function with ``*args``, ``**kwargs``
    or keyword-only parameters never counts. ``line`` is the ``def`` line and ``text`` is the
    function's name.

    Args:
        source: Python source text.

    Returns:
        The findings, in line order.

    Raises:
        ValueError: As ``broad_excepts``.
    """  # noqa: DOC502 raised by the body queue task sc6 writes
    _ = source
    not_written("sc6")


def check_source(source: str) -> list[Finding]:
    """Every rule's findings on ``source``, sorted by line, then by the rule's place in ``RULES``.

    Args:
        source: Python source text.

    Returns:
        The findings.

    Raises:
        ValueError: The source does not tokenize or parse.
    """  # noqa: DOC502 raised by the body queue task sc7 writes
    _ = source
    not_written("sc7")


def check_files(files: Mapping[str, str]) -> list[str]:
    """Report lines for every file: ``"<path>:<line>: <rule>: <text>"``, paths in sorted order.

    A file that does not parse gives the one line ``"<path>:0: parse: does not parse"`` and the
    others are still checked. Only paths ending in ``.py`` are checked; others are skipped.

    Args:
        files: Source text by repository-relative path.

    Returns:
        The report lines.
    """
    _ = files
    not_written("sc7")
