"""Tests for VaultTools handlers and class_for."""

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.vault_tools import VaultToolError, VaultTools


class _FakeClient:
    """A fake AivaultClient that records calls and returns a simple dict."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def read(self, cls: DataClass, rel: str) -> dict:
        self.calls.append(("read", (cls, rel)))
        return {"ok_from": "read"}

    def list(self, cls: DataClass, folder: str) -> dict:
        self.calls.append(("list", (cls, folder)))
        return {"ok_from": "list"}

    def search(self, cls: DataClass, query: str, limit: int) -> dict:
        self.calls.append(("search", (cls, query, limit)))
        return {"ok_from": "search"}

    def draft(self, cls: DataClass, name: str, text: str) -> dict:
        self.calls.append(("draft", (cls, name, text)))
        return {"ok_from": "draft"}


def _identity(
    workspace_class: DataClass = DataClass.INTERNAL,
    clearance: DataClass = DataClass.INTERNAL,
    seen_restricted: bool = False,
) -> Identity:
    return Identity(
        agent="a",
        profile="P01",
        workspace="w",
        workspace_class=workspace_class,
        clearance=clearance,
        principals=frozenset(),
        seen_restricted=seen_restricted,
    )


def test_1_internal_job_internal_clearance_read() -> None:
    """Internal job, internal clearance: notes.read with cls=internal calls fake.read."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    result = tools.read(who, {"cls": "internal", "rel": "foo.md"})
    assert result == {"ok_from": "read"}
    assert fake.calls == [("read", (DataClass.INTERNAL, "foo.md"))]


def test_2_internal_job_read_restricted_refused() -> None:
    """Internal job: reading cls=restricted is refused even with restricted clearance."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(clearance=DataClass.RESTRICTED)
    with pytest.raises(VaultToolError, match="restricted is above this job's class"):
        tools.read(who, {"cls": "restricted", "rel": "foo.md"})


def test_3_public_job_read_internal_refused() -> None:
    """Public job: reading cls=internal is refused."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(workspace_class=DataClass.PUBLIC)
    with pytest.raises(VaultToolError, match="internal is above this job's class"):
        tools.read(who, {"cls": "internal", "rel": "foo.md"})


def test_4_internal_job_read_public_allowed() -> None:
    """Reading below the job's class (internal job, cls=public) is allowed."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    result = tools.read(who, {"cls": "public", "rel": "foo.md"})
    assert result == {"ok_from": "read"}
    assert fake.calls == [("read", (DataClass.PUBLIC, "foo.md"))]


def test_5_invalid_cls_refused() -> None:
    """Cls missing, 'secret', ['internal'] and {} are each refused with VaultToolError."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    bad_cases = [
        {"rel": "x"},
        {"cls": "secret", "rel": "x"},
        {"cls": ["internal"], "rel": "x"},
        {"cls": {}, "rel": "x"},
    ]
    for bad in bad_cases:
        with pytest.raises(VaultToolError, match="cls must be public, internal or restricted"):
            tools.read(who, bad)


def test_6_draft_internal_job_public_refused_internal_allowed() -> None:
    """Draft from an internal job to public is refused; to internal is allowed."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    with pytest.raises(VaultToolError, match="a draft can't go below this job's class"):
        tools.draft(who, {"cls": "public", "name": "n", "text": "t"})
    result = tools.draft(who, {"cls": "internal", "name": "n", "text": "t"})
    assert result == {"ok_from": "draft"}


def test_7_draft_internal_job_internal_clearance_restricted_refused() -> None:
    """Draft from an internal job with internal clearance to restricted is refused."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity(clearance=DataClass.INTERNAL)
    with pytest.raises(VaultToolError, match="restricted is above the caller's clearance"):
        tools.draft(who, {"cls": "restricted", "name": "n", "text": "t"})


def test_8_draft_seen_restricted_internal_refused_restricted_allowed() -> None:
    """Draft with seen_restricted=True to internal is refused; to restricted is allowed."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who_internal = _identity(
        workspace_class=DataClass.INTERNAL,
        clearance=DataClass.RESTRICTED,
        seen_restricted=True,
    )
    with pytest.raises(
        VaultToolError,
        match=r"this job has seen restricted data; drafts go to restricted only",
    ):
        tools.draft(who_internal, {"cls": "internal", "name": "n", "text": "t"})
    who_restricted = _identity(
        workspace_class=DataClass.RESTRICTED,
        clearance=DataClass.RESTRICTED,
        seen_restricted=True,
    )
    result = tools.draft(who_restricted, {"cls": "restricted", "name": "n", "text": "t"})
    assert result == {"ok_from": "draft"}


def test_9_search_limit_refused_and_default() -> None:
    """notes.search limit 0, 51, True and '5' are refused; no limit sends SEARCH_LIMIT."""
    fake = _FakeClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    bad_limits = {"limit": 0}, {"limit": 51}, {"limit": True}, {"limit": "5"}
    for bad in bad_limits:
        with pytest.raises(VaultToolError, match="limit must be a whole number from 1 to 50"):
            tools.search(who, {"cls": "public", "query": "q", **bad})
    result = tools.search(who, {"cls": "public", "query": "q"})
    assert result == {"ok_from": "search"}
    assert fake.calls[-1] == ("search", (DataClass.PUBLIC, "q", 20))


def test_10_vault_call_error_becomes_vault_tool_error() -> None:
    """A fake whose read raises VaultCallError gives VaultToolError with the message."""

    class _ErrorClient:
        def read(self, cls: DataClass, rel: str) -> dict:
            raise VaultCallError("not_found", "No such note.")

        def list(self, cls: DataClass, folder: str) -> dict:
            raise VaultCallError("not_found", "No such note.")

        def search(self, cls: DataClass, query: str, limit: int) -> dict:
            raise VaultCallError("not_found", "No such note.")

        def draft(self, cls: DataClass, name: str, text: str) -> dict:
            raise VaultCallError("not_found", "No such note.")

    fake = _ErrorClient()
    tools = VaultTools(fake)  # type: ignore[arg-type]
    who = _identity()
    with pytest.raises(VaultToolError, match=r"not_found: No such note."):
        tools.read(who, {"cls": "public", "rel": "foo.md"})
