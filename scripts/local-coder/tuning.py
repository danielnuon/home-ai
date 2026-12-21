"""Persona-level usage totals for Phase 3 tuning records.

Reads attempt records and aggregates counts per persona, filtering to
review/failed/infra results and counting token measurements where both
input and output are non-negative exact ints.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

_PAT = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def persona_totals(
    attempts: Iterable[Mapping[str, object]],
) -> dict[str, dict[str, int]]:
    """Aggregate attempt metrics grouped by persona.

    Args:
        attempts: Iterable of attempt mappings. Each mapping may contain
            ``persona``, ``result``, ``tokens_in``, and ``tokens_out`` keys.

    Returns:
        A dict keyed by persona name (sorted). Each value is a dict with
        keys: ``attempts``, ``review``, ``failed``, ``infra``, ``measured``,
        ``tokens_in``, ``tokens_out``. Only personas with at least one
        qualifying row appear in the result.

    Raises:
        ValueError: If *attempts* is not iterable.
    """
    totals: dict[str, dict[str, int]] = {}

    for attempt in attempts:
        persona: object = attempt.get("persona", "")
        if not isinstance(persona, str) or not _PAT.match(persona):
            persona = "unspecified"

        result: object = attempt.get("result")
        if result not in ("review", "failed", "infra"):
            continue

        if persona not in totals:
            totals[persona] = {
                "attempts": 0,
                "review": 0,
                "failed": 0,
                "infra": 0,
                "measured": 0,
                "tokens_in": 0,
                "tokens_out": 0,
            }

        bucket = totals[persona]
        bucket["attempts"] += 1
        bucket[result] += 1

        tokens_in: object = attempt.get("tokens_in")
        tokens_out: object = attempt.get("tokens_out")

        if (
            isinstance(tokens_in, int)
            and not isinstance(tokens_in, bool)
            and tokens_in >= 0
            and isinstance(tokens_out, int)
            and not isinstance(tokens_out, bool)
            and tokens_out >= 0
        ):
            bucket["measured"] += 1
            bucket["tokens_in"] += tokens_in
            bucket["tokens_out"] += tokens_out

    return dict(sorted(totals.items()))
