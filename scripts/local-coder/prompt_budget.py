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
