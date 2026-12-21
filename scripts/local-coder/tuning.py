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


def compare_windows(
    before: Iterable[Mapping[str, object]],
    after: Iterable[Mapping[str, object]],
) -> list[dict[str, str | int | float | None]]:
    """Compare before/after persona totals for queue tuning.

    Calls persona_totals once on each input, then builds a row for every
    persona in the sorted union of keys.  Each row contains the persona
    name, attempt counts, pass percentages, and token totals.

    Args:
        before: Iterable of attempt mappings from the "before" window.
        after: Iterable of attempt mappings from the "after" window.

    Returns:
        A list of dicts keyed by persona with the following keys:
        ``persona``, ``before_attempts``, ``after_attempts``,
        ``before_pass_pct``, ``after_pass_pct``, ``before_tokens``,
        ``after_tokens``.

    Raises:
        ValueError: If *before* or *after* is not iterable.
    """
    before_totals = persona_totals(before)
    after_totals = persona_totals(after)

    all_personas = sorted(set(before_totals) | set(after_totals))

    rows: list[dict[str, str | int | float | None]] = []
    for persona in all_personas:
        b = before_totals.get(
            persona,
            {
                "attempts": 0,
                "review": 0,
                "failed": 0,
                "infra": 0,
                "measured": 0,
                "tokens_in": 0,
                "tokens_out": 0,
            },
        )
        a = after_totals.get(
            persona,
            {
                "attempts": 0,
                "review": 0,
                "failed": 0,
                "infra": 0,
                "measured": 0,
                "tokens_in": 0,
                "tokens_out": 0,
            },
        )

        # Pass percent: review / (review + failed) * 100, None when no non-infra result
        b_non_infra = b["review"] + b["failed"]
        a_non_infra = a["review"] + a["failed"]

        b_pass_pct: float | None = (
            round(b["review"] / b_non_infra * 100, 2) if b_non_infra else None
        )
        a_pass_pct: float | None = (
            round(a["review"] / a_non_infra * 100, 2) if a_non_infra else None
        )

        # Token total: input + output only if every attempt is measured
        # and at least one exists in that group, else None
        b_tokens: int | None = (
            b["tokens_in"] + b["tokens_out"]
            if b["measured"] == b["attempts"] and b["attempts"] > 0
            else None
        )
        a_tokens: int | None = (
            a["tokens_in"] + a["tokens_out"]
            if a["measured"] == a["attempts"] and a["attempts"] > 0
            else None
        )

        rows.append(
            {
                "persona": persona,
                "before_attempts": b["attempts"],
                "after_attempts": a["attempts"],
                "before_pass_pct": b_pass_pct,
                "after_pass_pct": a_pass_pct,
                "before_tokens": b_tokens,
                "after_tokens": a_tokens,
            }
        )

    return rows
