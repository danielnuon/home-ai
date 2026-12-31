"""Rotate weekly findings by age before applying the twenty-item limit."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from aiplatform.jobs.finding_request import requirement
from aiplatform.jobs.maintenance_triage import weekly_findings
from aiplatform.jobs.triage_reply import Verdict, parse_verdict, proven_test, verdict_messages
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


def run_triage(  # noqa: PLR0913, PLR0917
    findings: Findings,
    repo: str,
    ask: Callable[[list[dict[str, str]]], str],
    write_request: Callable[[str, str], str],
    stop: Callable[[], bool],
    triaged: Mapping[str, str],
    today: str,
) -> TriageReport:
    """Run one bounded weekly maintenance pass with an injected model.

    Gets rows with findings.register(repo, statuses=("open", "unconfirmed")).
    Uses select_week(rows, triaged). Iterates exactly those selected ids,
    ending early if stop() before a call. Asks with existing
    verdict_messages from aiplatform.jobs.triage_reply and uses parse_verdict.
    A ValueError from asking or parsing counts unread and does not change
    status. Other errors propagate (keep earlier changes). Never log
    messages or errors or write to disk. For parsed answers call apply_verdict
    with the snapshot from rows. It alone changes statuses and submits a
    request via the injected callback. No scheduling or approvals.

    Report checked counts all calls that got replies including unread and
    status races. Count outcomes real and unsent as real, doubted as
    doubted, unsent also in unsent, changed neither. requested holds
    nonempty paths returned by successful writes in order. Keep prior dates
    pruned by select_week and set today for every answer including unread
    and changed. Do not mutate input triaged.

    Args:
        findings: The findings register to query and update.
        repo: The repository to triage findings for.
        ask: A callable that receives messages and returns a reply string.
        write_request: A callable that writes a review request and returns text.
        stop: A callable that returns True to stop triage early.
        triaged: Mapping of finding id to the date it was previously triaged.
        today: The current date string to set for every answer.

    Returns:
        A TriageReport with counts and requested review request keys.
    """
    rows = findings.register(repo, statuses=("open", "unconfirmed"))
    selected_ids, prior_dates = select_week(rows, triaged)

    real_count: int = 0
    doubted_count: int = 0
    unread_count: int = 0
    unsent_count: int = 0
    checked: int = 0
    requested: list[str] = []
    new_triaged: dict[str, str] = dict(prior_dates)

    rows_by_id = {r.id: r for r in rows}

    for eid in selected_ids:
        if stop():
            break
        before = rows_by_id[eid]
        messages = verdict_messages(before)
        try:
            reply = ask(messages)
        except ValueError:
            unread_count += 1
            checked += 1
            new_triaged[eid] = today
            continue
        try:
            verdict = parse_verdict(reply)
        except ValueError:
            unread_count += 1
            checked += 1
            new_triaged[eid] = today
            continue

        checked += 1
        new_triaged[eid] = today

        outcome, result = apply_verdict(findings, before, verdict, write_request)

        if outcome == "real":
            real_count += 1
            if result:
                requested.append(result)
        elif outcome == "doubted":
            doubted_count += 1
        elif outcome == "unsent":
            unsent_count += 1
            real_count += 1
        elif outcome == "changed":
            pass

    return TriageReport(
        checked=checked,
        real=real_count,
        doubted=doubted_count,
        unread=unread_count,
        unsent=unsent_count,
        requested=tuple(requested),
        triaged=new_triaged,
    )
