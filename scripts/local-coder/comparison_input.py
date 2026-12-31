"""Audit-key mapping for the blind-arms comparison.

Provides a private function that shuffles twenty slice IDs into a
fixed-key mapping without exposing arm assignments to the auditor.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence

import comparison

_METRICS = ("blocking", "fixes", "survived", "model_s", "wall_s")


def audit_keys(ids: Sequence[str], seed: int) -> dict[str, str]:
    """Return a private shuffled mapping of twenty slice IDs.

    Validates the IDs via ``comparison.assign_arms``, then shuffles a
    sorted copy with a separate seeded RNG so the auditor sees no arm
    ordering.

    Args:
        ids: Exactly twenty distinct, nonblank slice IDs.
        seed: Seed for the private random number generator. Must be an
            ``int`` but not a ``bool``.

    Returns:
        An insertion-ordered mapping from ``"case-01"`` through
        ``"case-20"`` to the shuffled original IDs.

    Raises:
        ValueError: If *ids* is not exactly twenty items, contains
            duplicates or blanks, or *seed* is not a plain integer.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    comparison.assign_arms(ids, seed)

    sorted_ids = sorted(ids)
    rng = random.Random("audit:" + str(seed))
    rng.shuffle(sorted_ids)

    return {f"case-{i + 1:02d}": sorted_ids[i] for i in range(20)}


def audit_result(
    ids: Sequence[str],
    seed: int,
    cases: Mapping[str, Mapping[str, int | float]],
) -> dict[str, object]:
    """Audit the two-path comparison with blinded observations.

    Decodes the case keys, validates the observations, re-keys to
    original identifiers, and delegates to ``comparison.compare``.

    Args:
        ids: Exactly twenty distinct, nonblank slice IDs.
        seed: Seed for the private random number generator.
        cases: Mapping from ``"case-01"`` through ``"case-20"`` to
            metric dicts with keys blocking, fixes, survived, model_s,
            wall_s.

    Returns:
        The aggregate dict from ``comparison.compare`` containing
        ``"lean"``, ``"lifecycle"`` and ``"keep_lifecycle"``.

    Raises:
        ValueError: On any invalid input or overflow.
    """
    try:
        return _audit_result(ids, seed, cases)
    except (ValueError, TypeError, OverflowError):
        exc = ValueError("invalid input")
        exc.__suppress_context__ = True
        raise exc from None


def _audit_result(
    ids: Sequence[str],
    seed: int,
    cases: Mapping[str, Mapping[str, int | float]],
) -> dict[str, object]:
    """Internal audit logic without exception wrapping."""
    key_map = audit_keys(ids, seed)

    expected_keys = {f"case-{i + 1:02d}" for i in range(20)}
    if not isinstance(cases, Mapping):
        raise ValueError("invalid input")
    if set(cases.keys()) != expected_keys:
        raise ValueError("invalid input")

    observations: dict[str, dict[str, int | float]] = {}
    for case_id in expected_keys:
        metrics = cases[case_id]
        if not isinstance(metrics, Mapping):
            raise ValueError("invalid input")
        if set(metrics.keys()) != set(_METRICS):
            raise ValueError("invalid input")
        observations[key_map[case_id]] = dict(metrics)

    arms = comparison.assign_arms(ids, seed)
    return comparison.compare(arms, observations)


def score_trial(
    ids: Sequence[str],
    seed: int,
    findings: Mapping[str, Mapping[str, int]],
    costs: Mapping[str, tuple[float, float]],
) -> dict[str, object]:
    """Score a trial by combining blinded counts with measured times.

    Maps blinded case names to original IDs via audit_keys, pairs each
    finding with its corresponding (model_s, wall_s) from *costs*, and
    delegates to audit_result.

    Args:
        ids: Exactly twenty distinct, nonblank slice IDs.
        seed: Seed for the private random number generator.
        findings: Mapping from ``"case-01"`` through ``"case-20"`` to
            dicts with keys blocking, fixes, survived.
        costs: Mapping from original IDs to (model_s, wall_s) tuples.

    Returns:
        The aggregate dict from audit_result containing
        ``"lean"``, ``"lifecycle"`` and ``"keep_lifecycle"``.

    Raises:
        ValueError: If any input is malformed, missing keys, has wrong
            types, or overflows.
    """
    try:
        return _score_trial(ids, seed, findings, costs)
    except (ValueError, TypeError, OverflowError):
        exc = ValueError("invalid trial")
        exc.__suppress_context__ = True
        raise exc from None


def _score_trial(
    ids: Sequence[str],
    seed: int,
    findings: Mapping[str, Mapping[str, int]],
    costs: Mapping[str, tuple[float, float]],
) -> dict[str, object]:
    """Internal score logic without exception wrapping."""
    key_map = audit_keys(ids, seed)

    original_ids = set(ids)
    expected_keys = {f"case-{i + 1:02d}" for i in range(20)}
    if not isinstance(findings, Mapping):
        raise ValueError("invalid trial")
    if set(findings.keys()) != expected_keys:
        raise ValueError("invalid trial")
    if not isinstance(costs, Mapping):
        raise ValueError("invalid trial")
    if set(costs.keys()) != original_ids:
        raise ValueError("invalid trial")

    cases: dict[str, dict[str, int | float]] = {}
    for case_id in expected_keys:
        finding = findings[case_id]
        if not isinstance(finding, Mapping):
            raise ValueError("invalid trial")
        if set(finding.keys()) != {"blocking", "fixes", "survived"}:
            raise ValueError("invalid trial")
        original_id = key_map[case_id]
        if original_id not in costs:
            raise ValueError("invalid trial")
        cost = costs[original_id]
        if not isinstance(cost, tuple) or len(cost) != 2:
            raise ValueError("invalid trial")
        cases[case_id] = {
            "blocking": finding["blocking"],
            "fixes": finding["fixes"],
            "survived": finding["survived"],
            "model_s": cost[0],
            "wall_s": cost[1],
        }

    return audit_result(ids, seed, cases)
