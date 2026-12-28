"""Rotate weekly findings by age before applying the twenty-item limit."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from aiplatform.jobs.maintenance_triage import weekly_findings
from aiplatform.maintenance.findings import Finding

LIMIT = 20


@dataclass(frozen=True)
class TriageReport:
    """A frozen report of triage results."""

    checked: int
    real: int
    doubted: int
    unread: int
    unsent: int
    requested: tuple[str, ...] = field(default_factory=tuple)
    triaged: dict[str, str] = field(default_factory=dict)


def select_week(
    rows: Sequence[Finding], triaged: Mapping[str, str]
) -> tuple[tuple[str, ...], dict[str, str]]:
    """Select at most LIMIT ids for weekly triage, rotating by age.

    Args:
        rows: Sequence of Finding objects to consider for triage.
        triaged: Mapping of finding id to the date it was previously
            triaged.

    Returns:
        A tuple of at most LIMIT selected finding ids and a mapping
        of all eligible ids to their prior triaged dates.
    """
    eligible_ids = weekly_findings(rows, len(rows))
    sorted_ids = sorted(eligible_ids, key=lambda key: triaged.get(key, ""))
    selected = tuple(sorted_ids[:LIMIT])
    prior_dates: dict[str, str] = {}
    for eid in eligible_ids:
        if eid in triaged:
            prior_dates[eid] = triaged[eid]
    return (selected, prior_dates)
