"""Replay build-replay manifest cases into paired engine runs."""

from __future__ import annotations

import re
from collections.abc import Sequence

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

_ENGINES_FIRST = ("mini-swe-agent", "opencode")
_ENGINES_REVERSED = ("opencode", "mini-swe-agent")


def _validate_case(case: tuple[str, str, str, str]) -> None:
    """Validate a single case tuple.

    Raises:
        ValueError: If any field is invalid.
    """
    task_id, base_sha, reference_sha, spec_digest = case
    if not task_id or not task_id.strip():
        raise ValueError("task_id must be nonblank")
    if not _HEX40.match(base_sha):
        raise ValueError(f"invalid base_sha: {base_sha}")
    if not _HEX40.match(reference_sha):
        raise ValueError(f"invalid reference_sha: {reference_sha}")
    if base_sha == reference_sha:
        raise ValueError("base_sha and reference_sha must differ")
    if not _HEX64.match(spec_digest):
        raise ValueError(f"invalid spec_digest: {spec_digest}")


def paired_runs(
    cases: Sequence[tuple[str, str, str, str]],
    *,
    reverse_first: bool = False,
) -> tuple[tuple[str, str, str, str], ...]:
    """Build paired engine runs from approved build-replay cases.

    Args:
        cases: Ten unique nonblank task_id, full lowercase 40-hex base_sha,
            full lowercase 40-hex reference_sha (different from base_sha),
            and 64-hex spec_digest tuples.
        reverse_first: When True, *opencode* runs before *mini-swe-agent*
            for every case.  Defaults to False.

    Returns:
        Ten flat (task_id, engine, base_sha, digest) entries derived from
        the first five cases, two consecutive engines per item.

    Raises:
        ValueError: If *cases* is not exactly ten items, contains duplicate
            task ids, blank task ids, malformed hex values, identical base
            and reference shas, or *reverse_first* is not a bool.
    """
    if not isinstance(reverse_first, bool):
        raise ValueError("reverse_first must be a bool")
    if len(cases) != 10:
        raise ValueError("cases must contain exactly 10 items")

    seen_ids: set[str] = set()
    for case in cases:
        _validate_case(case)
        if case[0] in seen_ids:
            raise ValueError(f"duplicate task_id: {case[0]}")
        seen_ids.add(case[0])

    engines = _ENGINES_REVERSED if reverse_first else _ENGINES_FIRST

    results: list[tuple[str, str, str, str]] = []
    for case in cases[:5]:
        task_id, base_sha, _reference_sha, spec_digest = case
        for engine in engines:
            results.append((task_id, engine, base_sha, spec_digest))

    return tuple(results)
