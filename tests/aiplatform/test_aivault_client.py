"""Tests for AivaultClient and AivaultDraftWriter."""

import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.client import AivaultClient, AivaultDraftWriter, VaultCallError
from aiplatform.ipc import JsonLineServer
from aiplatform.tool_server.identity import DataClass

type _Reply = dict[str, Any]
type _Fixture = tuple[AivaultClient, list[_Reply], _Reply]


@pytest.fixture
def vault() -> Iterator[_Fixture]:
    """A short private socket per test, always closed even after a failed assertion."""
    record: list[_Reply] = []
    reply: _Reply = {"ok": True, "rel": "notes/a.md", "text": "hello"}

    def answer(uid: int, request: _Reply) -> _Reply:
        record.append(request)
        return reply

    # A long pytest temporary path can exceed the macOS UNIX socket limit.
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        socket = Path(folder) / "vault.sock"
        with JsonLineServer(socket, answer, mode=0o600) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                yield AivaultClient(path=socket), record, reply
            finally:
                server.shutdown()
                thread.join()


def test_read_sends_job_read_and_returns_answer_without_ok(vault: _Fixture) -> None:
    """Read sends the correct op and returns the answer without ok."""
    client, record, _ = vault
    result = client.read(DataClass.INTERNAL, "notes/a.md")
    assert len(record) == 1
    assert record[0] == {"op": "job.read", "cls": "internal", "rel": "notes/a.md"}
    assert "ok" not in result
    assert result == {"rel": "notes/a.md", "text": "hello"}


def test_list_sends_job_list_with_folder(vault: _Fixture) -> None:
    """List sends the correct op and fields."""
    client, record, _ = vault
    result = client.list(DataClass.PUBLIC, "inbox")
    assert record[0] == {"op": "job.list", "cls": "public", "folder": "inbox"}
    assert "ok" not in result


def test_search_sends_job_search_with_query_and_limit(vault: _Fixture) -> None:
    """Search sends the correct op and fields."""
    client, record, _ = vault
    result = client.search(DataClass.RESTRICTED, "hello", 10)
    assert record[0] == {"op": "job.search", "cls": "restricted", "query": "hello", "limit": 10}
    assert "ok" not in result


def test_draft_sends_job_draft_with_name_and_text(vault: _Fixture) -> None:
    """Draft sends the correct op and fields."""
    client, record, _ = vault
    result = client.draft(DataClass.INTERNAL, "x.md", "body")
    assert record[0] == {"op": "job.draft", "cls": "internal", "name": "x.md", "text": "body"}
    assert "ok" not in result


def test_cls_sent_as_public_internal_restricted(vault: _Fixture) -> None:
    """Cls is sent as 'public', 'internal', 'restricted' for the three classes."""
    client, record, _ = vault
    client.read(DataClass.PUBLIC, "a.md")
    client.read(DataClass.INTERNAL, "a.md")
    client.read(DataClass.RESTRICTED, "a.md")
    assert record[0]["cls"] == "public"
    assert record[1]["cls"] == "internal"
    assert record[2]["cls"] == "restricted"


def test_answer_ok_false_raises_vault_call_error(vault: _Fixture) -> None:
    """An answer with ok=False raises VaultCallError with code and message."""
    client, _, reply = vault
    reply.clear()
    reply.update({"ok": False, "error": "step_up_required", "message": "m"})
    with pytest.raises(VaultCallError) as exc_info:
        client.read(DataClass.INTERNAL, "notes/a.md")
    assert exc_info.value.code == "step_up_required"
    assert exc_info.value.message == "m"


def test_answer_ok_string_raises_vault_call_error(vault: _Fixture) -> None:
    """An answer with ok='yes' (not True) raises VaultCallError."""
    client, _, reply = vault
    reply.clear()
    reply.update({"ok": "yes"})
    with pytest.raises(VaultCallError):
        client.read(DataClass.INTERNAL, "notes/a.md")


def test_nonexistent_socket_raises_vault_call_error_unavailable(vault: _Fixture) -> None:
    """A socket path that does not exist raises VaultCallError with code 'unavailable'."""
    client = AivaultClient(path=vault[0].path.with_name("missing.sock"))
    with pytest.raises(VaultCallError) as exc_info:
        client.read(DataClass.INTERNAL, "notes/a.md")
    assert exc_info.value.code == "unavailable"


def test_write_draft_returns_rel(vault: _Fixture) -> None:
    """AivaultDraftWriter.write_draft returns the answer's rel."""
    client, _, _ = vault
    writer = AivaultDraftWriter(client)
    result = writer.write_draft(DataClass.INTERNAL, "x.md", "t")
    assert result == "notes/a.md"


def test_write_draft_propagates_vault_call_error(vault: _Fixture) -> None:
    """A refusal from draft propagates out of write_draft as VaultCallError."""
    client, _, reply = vault
    reply.clear()
    reply.update({"ok": False, "error": "refused", "message": "denied"})
    writer = AivaultDraftWriter(client)
    with pytest.raises(VaultCallError) as exc_info:
        writer.write_draft(DataClass.INTERNAL, "x.md", "t")
    assert exc_info.value.code == "refused"
