"""Rotate weekly findings by age before applying the twenty-item limit."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from aiplatform.jobs.finding_request import requirement
from aiplatform.jobs.maintenance_triage import weekly_findings
from aiplatform.jobs.triage_reply import Verdict, proven_test
from aiplatform.maintenance.findings import Finding, Findings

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


def apply_verdict(
    findings: Findings,
    before: Finding,
    verdict: Verdict,
    write_request: Callable[[str, str], str],
) -> tuple[str, str]:
    """Re-read findings before applying a triage verdict.

    Re-reads the finding's status to detect changes during the model call.
    Moves open to unconfirmed if not real, unconfirmed to open if real.
    Returns the verdict outcome and optional request text.

    Args:
        findings: The findings register to query and update.
        before: The finding as it was before the model call.
        verdict: The model's verdict on the finding.
        write_request: A callable that writes a review request and returns text.

    Returns:
        A tuple of (outcome, result) where outcome is one of
        "changed", "doubted", "real", or "unsent".
    """
    current = findings.get(before.id)
    if current.status != before.status:
        return ("changed", "")

    if verdict.real and current.status == "unconfirmed":
        findings.set_status(current.id, "open")
        current = findings.get(current.id)
    elif not verdict.real and current.status == "open":
        findings.set_status(current.id, "unconfirmed")
        current = findings.get(current.id)

    if not verdict.real:
        return ("doubted", "")

    node = proven_test(current, verdict)
    if not node:
        return ("real", "")

    key = "finding-" + hashlib.sha256(current.id.encode()).hexdigest()[:16]
    try:
        req = requirement(current, node)
    except ValueError:
        return ("unsent", "")
    try:
        result = write_request(key, req)
        return ("real", result)
    except Exception:  # noqa: BLE001
        return ("unsent", "")
