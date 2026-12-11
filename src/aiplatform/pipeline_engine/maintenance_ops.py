"""The findings register for Brain's Maintenance page, as engine operations (14.5; decision 239).

Brain's user may list the register and close or reopen a finding; nothing else. The register is
``maintenance.findings.Findings`` on its own connection to ``tasks.db``, so its transactions never
interleave with the work store's. Scans that fill the register arrive with Phase 14 slice 2.
"""

import threading
from collections.abc import Callable
from typing import Any

from aiplatform.maintenance.findings import Finding, FindingError, Findings
from aiplatform.pipeline_engine.endpoints import EndpointError

type Json = dict[str, Any]

MAX_REASON = 500
"""Longest won't-fix reason kept on a finding."""

GONE = "That finding isn't in the register."
"""The refusal for an unknown finding id; Brain turns it into a not-found."""

SHOWN = ("open", "unconfirmed", "fix-in-review", "proposed", "wont-fix")
"""Statuses the page lists; ``fixed`` findings leave the page (the weekly report keeps them)."""


def finding_json(finding: Finding) -> Json:
    """A finding as the operations answer it: every field, evidence as a list, and priority."""
    return {
        "id": finding.id,
        "repo": finding.repo,
        "title": finding.title,
        "detail": finding.detail,
        "location": finding.location,
        "category": finding.category,
        "severity": finding.severity,
        "confidence": finding.confidence,
        "blast_radius": finding.blast_radius,
        "effort": finding.effort,
        "priority": finding.priority,
        "evidence": list(finding.evidence),
        "status": finding.status,
        "link": finding.link,
        "reason": finding.reason,
        "first_seen": finding.first_seen,
        "last_seen": finding.last_seen,
    }


class MaintenanceOps:
    """``maintenance.*`` operations over one ``Findings`` register."""

    def __init__(self, findings: Findings) -> None:
        """Serve ``findings``; one lock keeps each operation whole."""
        self.findings = findings
        self._lock = threading.Lock()

    def ops(self) -> dict[str, Callable[[Json], Json]]:
        """The operations, by name, for ``ChatEndpoints`` to serve to Brain."""
        return {
            "maintenance.findings": self._list,
            "maintenance.wont_fix": self._wont_fix,
            "maintenance.reopen": self._reopen,
        }

    def _list(self, _: Json) -> Json:
        """Every shown finding of every repository, highest priority first per repository."""
        with self._lock:
            repos = [
                str(row[0])
                for row in self.findings.conn.execute(
                    "SELECT DISTINCT repo FROM findings ORDER BY repo"
                )
            ]
            return {
                "findings": [
                    finding_json(finding)
                    for repo in repos
                    for finding in self.findings.register(repo, statuses=SHOWN)
                ]
            }

    def _get(self, request: Json) -> Finding:
        """The finding the request names.

        Args:
            request: Carries ``finding``.

        Returns:
            The finding.

        Raises:
            EndpointError: No such finding.
        """
        try:
            return self.findings.get(str(request.get("finding", "")))
        except KeyError:
            raise EndpointError(GONE) from None

    def _wont_fix(self, request: Json) -> Json:
        """Close a finding as won't-fix with the Owner's reason (it stays in the register).

        Raises:
            EndpointError: Unknown finding, no reason, or a move the register refuses.
        """  # noqa: DOC201 DOC101 DOC103
        reason = str(request.get("reason", "")).strip()
        if not reason:
            raise EndpointError("Say why it won't be fixed; the reason stays on the finding.")
        if len(reason) > MAX_REASON:
            raise EndpointError(f"Keep the reason under {MAX_REASON} characters.")
        with self._lock:
            finding = self._get(request)
            if finding.status == "wont-fix":
                raise EndpointError("That finding is already marked won't-fix.")
            try:
                self.findings.set_status(finding.id, "wont-fix", reason=reason)
            except FindingError as exc:
                raise EndpointError(str(exc)) from None
            return {"finding": finding_json(self.findings.get(finding.id))}

    def _reopen(self, request: Json) -> Json:
        """Reopen a won't-fix finding: the Undo of closing it.

        Raises:
            EndpointError: Unknown finding, or it is not won't-fix.
        """  # noqa: DOC201 DOC101 DOC103
        with self._lock:
            finding = self._get(request)
            if finding.status != "wont-fix":
                raise EndpointError("That finding is already open.")
            self.findings.set_status(finding.id, "open")
            return {"finding": finding_json(self.findings.get(finding.id))}
