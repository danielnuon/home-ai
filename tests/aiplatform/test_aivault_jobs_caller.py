"""The queue's non-code job runner as an aivault caller: job ops, public and internal only."""

import dataclasses
from typing import Any

from aiplatform.aivault.service import JOB_OPS, VaultService

from .test_aivault_service import BRAIN, TOOLS, vault

JOBS = 501
__all__ = ["vault"]  # the fixture, re-exported for pytest


def _jobs(service: VaultService, uid: int = JOBS) -> VaultService:
    return dataclasses.replace(service, jobs_uid=uid)


def test_jobs_caller_reads_and_drafts_internal(vault: VaultService) -> None:
    """The runner reads an internal note and writes an internal draft."""
    service = _jobs(vault)
    got = service.handle(JOBS, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})
    assert got["ok"] is True and "Roof" in got["text"]
    draft = {"op": "job.draft", "cls": "internal", "name": "n.md", "text": "# N\n"}
    assert service.handle(JOBS, draft)["ok"] is True


def test_jobs_caller_never_touches_restricted(vault: VaultService) -> None:
    """Every job op on the restricted class is forbidden, and nothing is written."""
    service = _jobs(vault)
    requests: list[dict[str, Any]] = [
        {"op": "job.read", "cls": "restricted", "rel": "projects/taxes.md"},
        {"op": "job.list", "cls": "restricted", "folder": "projects"},
        {"op": "job.search", "cls": "restricted", "query": "tax", "limit": 5},
        {"op": "job.draft", "cls": "restricted", "name": "x.md", "text": "# X\n"},
    ]
    for request in requests:
        got = service.handle(JOBS, request)
        assert got == {
            "ok": False,
            "error": "forbidden",
            "message": "The job runner never reads or drafts restricted notes.",
        }
    assert not list((vault.root / "restricted" / "drafts").glob("*.md"))


def test_jobs_caller_gets_no_brain_ops(vault: VaultService) -> None:
    """The runner cannot call Brain's ops (areas, notes, capture)."""
    service = _jobs(vault)
    for op in ("brain.areas", "brain.note", "brain.capture"):
        assert service.handle(JOBS, {"op": op})["error"] == "forbidden"
    assert set(JOB_OPS) == {"job.read", "job.list", "job.search", "job.draft"}


def test_jobs_caller_off_by_default(vault: VaultService) -> None:
    """With no jobs_uid, that user ID is a stranger."""
    got = vault.handle(JOBS, {"op": "job.read", "cls": "public", "rel": "projects/site.md"})
    assert got["error"] == "forbidden"


def test_jobs_uid_shared_with_brain_or_tools_changes_nothing(vault: VaultService) -> None:
    """A jobs_uid equal to Brain's or the tool server's never widens or narrows either."""
    as_brain = _jobs(vault, BRAIN)
    assert (
        as_brain.handle(BRAIN, {"op": "job.read", "cls": "public", "rel": "x.md"})["error"]
        == "forbidden"
    )
    as_tools = _jobs(vault, TOOLS)
    got = as_tools.handle(
        TOOLS, {"op": "job.read", "cls": "restricted", "rel": "projects/taxes.md"}
    )
    assert got["ok"] is True


def test_jobs_ops_are_audited_as_jobs(vault: VaultService) -> None:
    """Each runner op writes one audit line with actor "jobs", class and path."""
    events: list[dict[str, Any]] = []
    service = dataclasses.replace(vault, jobs_uid=JOBS, audit=events.append)
    service.handle(JOBS, {"op": "job.read", "cls": "internal", "rel": "projects/roof.md"})
    service.handle(JOBS, {"op": "job.read", "cls": "restricted", "rel": "projects/taxes.md"})
    assert [(e["actor"], e["target"], e["result"]) for e in events] == [
        ("jobs", "internal", "ok"),
        ("jobs", "restricted", "forbidden"),
    ]
    assert events[0]["detail"] == {"path": "projects/roof.md"}
