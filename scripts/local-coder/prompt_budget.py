"""Estimate whether a factory spec fits within a token budget.

Pure computation: no I/O.  The injected ``count_tokens`` callable is used on the
spec text and on every named-file excerpt.  The total must be strictly below 60 %
of the given cap.
"""

from collections.abc import Callable, Iterable


def _validate_count(value: int, text: str) -> int:
    """Validate a token-count return value.

    Args:
        value: The value returned by ``count_tokens``.
        text: The text that was counted (used for the zero-check).

    Returns:
        *value* when it is valid.

    Raises:
        ValueError: When *value* is a bool, negative, non-int, or zero for
            nonempty text.
    """
    if isinstance(value, bool):
        raise ValueError("count_tokens must not return a bool")
    if not isinstance(value, int):
        raise ValueError("count_tokens must return an int")
    if value < 0:
        raise ValueError("count_tokens must not return a negative value")
    if value == 0 and text:
        raise ValueError("count_tokens returned zero for nonempty text")
    return value


def excerpt(text: str, first: int, last: int) -> str:
    r"""Return an inclusive 1-based line slice of *text*, like ``sed -n``.

    Only LF (``\\n``) counts as a line boundary; bare CR, form feed and
    Unicode separators belong to the line.  A trailing LF creates no extra
    line.  If *last* exceeds the available lines it is clipped at EOF.

    Args:
        text: The source string to slice.  Must be a non-empty ``str``.
        first: The 1-based index of the first line to include.
        last: The 1-based index of the last line to include.

    Returns:
        The substring containing lines *first* through *last* inclusive,
        preserving all original characters (LF, CRLF, missing final newline).

    Raises:
        ValueError: When *text* is empty, *first* or *last* is not a plain
            ``int`` (``bool`` is rejected), *first* is less than 1,
            *last* is less than *first*, or *first* exceeds the number of
            lines in *text*.
    """
    # --- type checks (reject bools before int check) ---
    if isinstance(first, bool) or not isinstance(first, int):
        raise ValueError("first must be a plain int")
    if isinstance(last, bool) or not isinstance(last, int):
        raise ValueError("last must be a plain int")
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    # --- empty source ---
    if not text:
        raise ValueError("text must not be empty")

    # --- range validation ---
    if first < 1:
        raise ValueError("first must be >= 1")
    if last < first:
        raise ValueError("last must be >= first")

    # --- find LF positions (only LF is a line boundary) ---
    lf_positions: list[int] = [i for i, c in enumerate(text) if c == "\n"]
    num_lines = len(lf_positions) + (0 if text.endswith("\n") else 1)

    # --- first line must exist ---
    if first > num_lines:
        raise ValueError("first line does not exist")

    # --- compute slice boundaries ---
    start = 0 if first == 1 else lf_positions[first - 2] + 1
    end = lf_positions[last - 1] + 1 if last <= len(lf_positions) else len(text)

    return text[start:end]


def within_budget(
    spec: str,
    excerpts: Iterable[str],
    cap: int,
    count_tokens: Callable[[str], int],
) -> bool:
    """Return True when the spec plus its excerpts fit under 60 % of *cap*.

    Args:
        spec: The spec text.  Must be non-blank.
        excerpts: An iterable of file-excerpt strings.  Each must be a plain
            ``str`` (not a bool, not a non-string).  Duplicates are counted
            separately.
        cap: The context cap in tokens.  Must be a positive plain integer
            (``bool`` is rejected).
        count_tokens: A callable that returns the token count of a string.
            Failures are propagated.

    Returns:
        True only when *spec* is non-blank, *cap* is a positive integer and the
        total token count is strictly below 60 % of *cap*.

    Raises:
        ValueError: When *spec* is not a non-blank string, *cap* is not a positive integer, any
            excerpt is not a string, *excerpts* is a string itself, or
            *count_tokens* returns an invalid value.
    """
    # --- validate spec ---
    if not isinstance(spec, str):
        raise ValueError("spec must be a string")
    if not spec or not spec.strip():
        raise ValueError("spec must be non-blank")

    # --- validate cap ---
    if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
        raise ValueError("cap must be a positive integer")

    # --- excerpts must be an iterable, not a string ---
    if isinstance(excerpts, str):
        raise ValueError("excerpts must be an iterable of strings, not a string")

    # --- iterate once, validate and sum ---
    total = _validate_count(count_tokens(spec), spec)
    for excerpt in excerpts:
        if isinstance(excerpt, bool) or not isinstance(excerpt, str):
            raise ValueError("each excerpt must be a string")
        total += _validate_count(count_tokens(excerpt), excerpt)

    # total < 60% of cap, using exact integer arithmetic:
    # total / cap < 60 / 100  <=>  total * 100 < cap * 60
    return total * 100 < cap * 60


def ranges_fit(
    spec: str,
    ranges: Iterable[tuple[str, int, int]],
    cap: int,
    count_tokens: Callable[[str], int],
    source_for: Callable[[str], str],
) -> bool:
    """Return True when the spec plus named-file excerpts fit under 60 % of *cap*.

    This is a thin bridge over :func:`within_budget` that materialises excerpts
    from a list of trusted ``(key, first, last)`` rows.  No parsing, path
    handling or file reads are performed here.

    Args:
        spec: The spec text.  Must be non-blank.
        ranges: An iterable of 3-tuples ``(key, first, last)`` where *key* is
            an opaque non-empty non-whitespace string, and *first* and *last*
            are 1-based inclusive line indices.  Order and repetitions are
            preserved.
        cap: The context cap in tokens.  Must be a positive plain integer
            (``bool`` is rejected).
        count_tokens: A callable that returns the token count of a string.
            Failures are propagated.
        source_for: A callable that maps a *key* to its source text.
            Failures are propagated.

    Returns:
        True only when *spec* is non-blank, *cap* is a positive integer and the
        total token count is strictly below 60 % of *cap*.

    Raises:
        ValueError: When *spec* is not a non-blank string, *cap* is not a
            positive integer, *ranges* is a string or bytes instead of an
            iterable, any row is not a 3-tuple, or *count_tokens* /
            *source_for* raise.
    """
    # --- validate cap (within_budget also checks spec, but we validate ranges first) ---
    if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
        raise ValueError("cap must be a positive integer")

    # --- ranges must be an iterable, not a string or bytes ---
    if isinstance(ranges, (str, bytes)):
        raise ValueError("ranges must be an iterable of 3-tuples, not a string or bytes")

    # --- materialise excerpts, validating each row ---
    excerpts: list[str] = []
    for row in ranges:
        if not isinstance(row, tuple) or len(row) != 3:
            raise ValueError("each row must be a 3-tuple (key, first, last)")
        key, first, last = row
        # key must be a non-empty non-whitespace string
        if not isinstance(key, str) or not key or not key.strip():
            raise ValueError("key must be a non-empty non-whitespace string")
        # first and last must be plain ints (bools rejected)
        if isinstance(first, bool) or not isinstance(first, int):
            raise ValueError("first must be a plain int")
        if isinstance(last, bool) or not isinstance(last, int):
            raise ValueError("last must be a plain int")
        src = source_for(key)
        excerpts.append(excerpt(src, first, last))

    return within_budget(spec, excerpts, cap, count_tokens)
