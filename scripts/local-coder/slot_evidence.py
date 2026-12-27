"""Evaluate first-word timing evidence for a concurrency trial.

This module provides a single offline function that inspects decoded
interactive-measurement rows and returns a status based on the
``first_word_ms`` field.
"""

from collections.abc import Iterable, Mapping
from math import isfinite


def _is_valid_number(value: object) -> bool:
    """Return True if *value* is a non-bool numeric that is non-negative."""
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not isfinite(value):
        return False
    return not value < 0


def chat_signal(rows: Iterable[Mapping[str, object]]) -> str:
    """Return a status string from *rows* based on ``first_word_ms`` values.

    Args:
        rows: An iterable of mappings, each representing one already-decoded
            interactive measurement in the trial window.

    Returns:
        ``'slow'`` if any *first_word_ms* exceeds 3000 (exactly 3000 passes).
        ``'unknown'`` if there are no rows, any *first_word_ms* is missing,
        ``None``, a ``bool``, negative, non-finite, or a non-number, or if a
        row is not a mapping.  ``'ok'`` otherwise.
    """
    slow = False
    unknown = False
    saw_row = False

    for row in rows:
        if not isinstance(row, Mapping):
            unknown = True
            continue
        saw_row = True
        value = row.get("first_word_ms")
        if value is None or not _is_valid_number(value):
            unknown = True
        elif value > 3000:
            slow = True

    if slow:
        return "slow"
    if not saw_row or unknown:
        return "unknown"
    return "ok"
