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
    """Select at most LIMIT ids for weekly triage, rotating by age."""
    eligible_ids = weekly_findings(rows, len(rows))
    id_to_first_seen: dict[str, str] = {}
    for f in rows:
        if f.id in eligible_ids:
            id_to_first_seen[f.id] = f.first_seen

    def _sort_key(key: str) -> tuple[str, str, str]:
        date = id_to_first_seen.get(key, "")
        if not date:
            return (triaged.get(key, ""), "\xff", key)
        return (triaged.get(key, ""), date, key)

    sorted_ids = sorted(eligible_ids, key=_sort_key)
    selected = tuple(sorted_ids[:LIMIT])
    prior_dates: dict[str, str] = {}
    for eid in eligible_ids:
        if eid in triaged:
            prior_dates[eid] = triaged[eid]
    return (selected, prior_dates)
