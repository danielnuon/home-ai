"""Brain's Maintenance page on the engine's findings register (14.5; decision 239).

``EngineMaintenance`` stands in front of the backend Brain already has, like ``EngineWork``, and
answers only ``maintenance``, ``wont_fix`` and ``reopen_finding`` from the engine's
``maintenance.*`` operations. Pausing the pipeline and the fix batch still go to that backend.
Until scans run (Phase 14 slice 2) the register is empty, the page lists no products, fixes or
trends, and its summary says so rather than showing figures. The engine enforces every rule;
this module only maps.
"""

import os
from typing import Any, Literal

from aiplatform.pipeline_engine.maintenance_ops import GONE
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.protocols import PipelineEngine
from control_center.contract.status import Finding, MaintenanceOverview

NO_SCANS = "No scans yet: the scanners arrive with the next Phase 14 slice."
"""The summary while the register is empty."""


def severity(score: int) -> Literal["high", "medium", "low"]:
    """The contract's three severities from the register's 1-5: 4-5 high, 3 medium, 1-2 low."""
    return "high" if score >= 4 else "medium" if score == 3 else "low"


def finding_contract(row: dict[str, Any]) -> Finding:
    """One finding as the Maintenance page shows it.

    ``row`` is a dict as ``maintenance_ops.finding_json`` returns it. Field by field:

    - ``id``, ``title``, ``detail``, ``evidence`` (a list): copied.
    - ``severity``: ``severity(row["severity"])``.
    - ``product``: ``row["repo"]``.
    - ``meta``: ``f"{row['category']} · {location} · priority {row['priority']:.1f}"`` where
      ``location`` is ``row["location"]`` or ``"whole repository"`` when it is empty.
    - ``state``: ``"wont_fix"`` when ``row["status"] == "wont-fix"``, else ``"open"``.
    - ``reason``: ``row["reason"]`` when the state is ``wont_fix``, else None.

    Args:
        row: The engine's finding.

    Returns:
        The contract finding.
    """
    closed = row["status"] == "wont-fix"
    location = row["location"] or "whole repository"
    return Finding(
        id=row["id"],
        severity=severity(int(row["severity"])),
        title=row["title"],
        meta=f"{row['category']} · {location} · priority {row['priority']:.1f}",
        product=row["repo"],
        detail=row["detail"],
        evidence=list(row["evidence"]),
        state="wont_fix" if closed else "open",
        reason=row["reason"] if closed else None,
    )


def overview(rows: list[dict[str, Any]]) -> MaintenanceOverview:
    """The Maintenance page from the engine's findings, in the order given.

    ``running`` False; ``stats``, ``products``, ``batch`` and ``trends`` empty lists (nothing
    measures them yet); ``findings`` mapped with ``finding_contract``. ``summary``: ``NO_SCANS``
    when ``rows`` is empty, else ``f"{open} open findings · {closed} won't-fix"`` counting the
    mapped states.

    Args:
        rows: The engine's findings.

    Returns:
        The page.
    """
    findings = [finding_contract(row) for row in rows]
    closed = sum(1 for finding in findings if finding.state == "wont_fix")
    summary = f"{len(findings) - closed} open findings · {closed} won't-fix" if rows else NO_SCANS
    return MaintenanceOverview(
        running=False,
        summary=summary,
        stats=[],
        products=[],
        batch=[],
        findings=findings,
        trends=[],
    )


class EngineMaintenance:
    """The findings register from the engine, everything else from ``inner``."""

    def __init__(self, inner: PipelineEngine, endpoints: Any) -> None:
        """Serve findings from ``endpoints`` (``ChatEndpoints``) as this process's user."""
        self._inner = inner
        self._endpoints = endpoints
        self._uid = os.getuid()

    def __getattr__(self, name: str) -> Any:
        """Every other ``PipelineEngine`` call goes to the backend Brain already had."""
        return getattr(self._inner, name)

    def _call(self, op: str, **fields: str) -> dict[str, Any]:
        """One ``maintenance.*`` operation.

        Args:
            op: The operation.
            **fields: Its request fields.

        Returns:
            The answer.

        Raises:
            NotFoundError: The finding is not in the register.
            ConflictError: The engine refused the change.
        """
        answer: dict[str, Any] = self._endpoints.handle(self._uid, {"op": op, **fields})
        if answer.get("ok"):
            return answer
        reason = str(answer.get("reason") or answer.get("error"))
        if reason == GONE:
            raise NotFoundError(reason)
        raise ConflictError(reason)

    def maintenance(self) -> MaintenanceOverview:
        """The Maintenance page on the register."""
        return overview(list(self._call("maintenance.findings")["findings"]))

    def wont_fix(self, finding_id: str, reason: str) -> Finding:
        """Close a finding as won't-fix; the reason stays on it."""
        answer = self._call("maintenance.wont_fix", finding=finding_id, reason=reason)
        return finding_contract(answer["finding"])

    def reopen_finding(self, finding_id: str) -> Finding:
        """Reopen a won't-fix finding."""
        return finding_contract(self._call("maintenance.reopen", finding=finding_id)["finding"])
