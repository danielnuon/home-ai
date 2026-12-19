"""Test the optional vault handler wiring in ToolServer.

Verifies that ToolServer accepts a ``vault`` keyword after ``records``,
defaulting to ``None``.  With ``None`` no notes handler is registered;
with a ``VaultTools`` instance all ``vault_tools.TOOLS`` are registered.
Calls the registered ``notes.read`` handler with a fake recording client
and a public identity.  Verifies public succeeds with exact class and rel
and a request for internal raises ``VaultToolError`` before any read.
Uses an isolated recording audit and synthetic inputs.
"""

import pytest

from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.server import ToolServer
from aiplatform.tool_server.vault_tools import VaultToolError, VaultTools
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import template_policy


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


def _public_identity() -> Identity:
    """A public workspace identity with internal clearance."""
    return Identity(
        agent="TestAgent",
        profile="P01",
        workspace="/tmp/ws",
        workspace_class=DataClass.PUBLIC,
        clearance=DataClass.INTERNAL,
        principals=frozenset(),
    )


def test_vault_none_no_notes_handler() -> None:
    """ToolServer with vault=None has no notes handlers."""
    audit = RecordingAudit()
    server = ToolServer(
        policy=template_policy(),
        audit=audit,
        vault=None,
    )
    assert "notes.read" not in server.handlers
    assert "notes.list" not in server.handlers
    assert "notes.search" not in server.handlers
    assert "notes.draft" not in server.handlers


def test_vault_instance_registers_all_tools() -> None:
    """ToolServer with VaultTools(fake) registers all vault_tools.TOOLS."""
    audit = RecordingAudit()
    fake = _FakeClient()
    server = ToolServer(
        policy=template_policy(),
        audit=audit,
        vault=VaultTools(fake),  # type: ignore[arg-type]
    )
    for tool in ("notes.read", "notes.list", "notes.search", "notes.draft"):
        assert tool in server.handlers, f"{tool} should be registered"


def test_notes_read_public_succeeds_with_exact_class_and_rel() -> None:
    """notes.read with cls=public succeeds, calling fake.read with exact args."""
    audit = RecordingAudit()
    fake = _FakeClient()
    server = ToolServer(
        policy=template_policy(),
        audit=audit,
        vault=VaultTools(fake),  # type: ignore[arg-type]
    )
    who = _public_identity()
    result = server.call(who, "notes.read", {"cls": "public", "rel": "foo.md"})
    assert result["status"] == "ok"
    assert result["result"] == {"ok_from": "read"}
    assert fake.calls == [("read", (DataClass.PUBLIC, "foo.md"))]


def test_notes_read_internal_raises_vault_tool_error_before_read() -> None:
    """notes.read with cls=internal raises VaultToolError before any client call."""
    audit = RecordingAudit()
    fake = _FakeClient()
    server = ToolServer(
        policy=template_policy(),
        audit=audit,
        vault=VaultTools(fake),  # type: ignore[arg-type]
    )
    who = _public_identity()
    with pytest.raises(VaultToolError, match="internal is above this job's class"):
        server.call(who, "notes.read", {"cls": "internal", "rel": "bar.md"})
    assert fake.calls == []
