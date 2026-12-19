"""Test the optional vault handler wiring in ToolServer.

Verifies that ToolServer accepts a ``vault`` keyword after ``records``,
defaulting to ``None``.  With ``None`` no notes handler is registered;
with a ``VaultTools`` instance all ``vault_tools.TOOLS`` are registered.
Calls the registered ``notes.read`` handler with a fake recording client
and a public identity.  Verifies public succeeds with exact class and rel
and a request for internal raises ``VaultToolError`` before any read.
Uses an isolated recording audit and synthetic inputs.
"""

from dataclasses import replace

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
        tools=frozenset({"notes.read", "notes.search", "notes.list", "notes.draft"}),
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
        server.handlers["notes.read"](who, {"cls": "internal", "rel": "bar.md"})
    result = server.call(who, "notes.read", {"cls": "internal", "rel": "bar.md"})
    assert result["status"] == "error"
    assert audit.events[-1]["status"] == "error"
    assert fake.calls == []


@pytest.mark.parametrize("grants", [None, frozenset(), frozenset({"notes.list"})])
def test_no_implicit_vault_grant(grants: frozenset[str] | None) -> None:
    """A profile alone cannot give an existing or unscoped session new note access."""
    fake = _FakeClient()
    audit = RecordingAudit()
    server = ToolServer(policy=template_policy(), audit=audit, vault=VaultTools(fake))
    who = replace(_public_identity(), tools=grants)
    assert "notes.read" not in server.tools_for(who)
    result = server.call(who, "notes.read", {"cls": "public", "rel": "private-name"})
    assert result["status"] == "denied"
    assert not fake.calls
    assert audit.events[-1]["args_masked"] == {}
    assert "private-name" not in repr(audit.events)


def test_audit_omits_every_vault_argument() -> None:
    """Keep queries, text, principals and file names out of audit even on refusal."""
    fake = _FakeClient()
    who = _public_identity()
    audit = RecordingAudit()
    server = ToolServer(policy=template_policy(), audit=audit, vault=VaultTools(fake))
    assert "notes.draft" in server.tools_for(who)
    assert "notes.read" not in ToolServer(policy=template_policy(), audit=audit).tools_for(who)
    for tool, args, status in [
        ("notes.draft", {"cls": "internal", "name": "canary.md", "text": "canary text"}, "ok"),
        ("notes.list", {"cls": "public", "folder": "canary-folder"}, "ok"),
        ("notes.search", {"cls": "public", "query": "canary query"}, "ok"),
        ("notes.read", {"cls": "internal", "rel": "canary.md"}, "error"),
        ("notes.read", {"cls": "public", "principal": "canary", "rel": "canary.md"}, "denied"),
        ("notes.read", {"cls": "public", "principal": ["canary"]}, "denied"),
    ]:
        assert server.call(who, tool, args)["status"] == status
        assert audit.events[-1]["status"] == status
        assert audit.events[-1]["args_masked"] == {}
    assert "canary" not in repr(audit.events)
    assert len(fake.calls) == 3


def test_command_supplies_configured_vault_socket(tmp_path, monkeypatch) -> None:
    """Exercise the actual CLI setup with no service, Docker or audit connections."""
    from unittest.mock import MagicMock

    from aiplatform.tool_server import __main__ as command

    sock = tmp_path / "test.sock"
    http = MagicMock()
    monkeypatch.setattr(command, "load_policy", lambda path: template_policy())
    monkeypatch.setattr(command, "AuditClient", MagicMock())
    monkeypatch.setattr(command, "ensure_egress_network", lambda client: False)
    monkeypatch.setattr(command, "JsonLineServer", MagicMock())
    monkeypatch.setattr(command, "ToolHttpServer", http)
    assert command.main(["--data-root", str(tmp_path), "--aivault-socket", str(sock)]) == 0
    server = http.call_args.args[1]
    assert server.handlers["notes.read"].__self__.client.path == sock
    assert "records.read" in server.handlers


def test_legacy_personal_tools_keep_normal_audit_without_implicit_notes_grants() -> None:
    """Only note tools require explicit grants and suppress all caller-supplied audit fields."""
    audit = RecordingAudit()
    server = ToolServer(policy=template_policy(), audit=audit, vault=VaultTools(_FakeClient()))
    who = replace(_public_identity(), tools=None)
    assert "records.read" in server.tools_for(who)
    args = {"synthetic": "sample"}
    server.call(who, "records.read", args)
    assert audit.events[-1]["args_masked"] == args
    assert audit.events[-1]["reason"] != "vault policy"
    refusal = server.call(who, "notes.read", {"cls": "public", "rel": "notes/a.md"})
    assert refusal == {"status": "denied", "reason": "vault access needs explicit persona grants"}
    assert audit.events[-1]["reason"] == "vault policy"
