"""Tests for AivaultClient and AivaultDraftWriter."""

import threading
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.client import AivaultClient, AivaultDraftWriter, VaultCallError
from aiplatform.ipc import JsonLineServer
from aiplatform.tool_server.identity import DataClass


def _handler_factory(record: list[dict[str, Any]]) -> Any:
    """Return a handler that records each request and returns a default success answer."""

    def handler(uid: int, request: dict[str, Any]) -> dict[str, Any]:
        record.append(request)
        return {"ok": True, "rel": "notes/a.md", "text": "hello"}

    return handler


def _start_server(
    handler_fn: Any = None,
) -> tuple[Any, list[dict[str, Any]]]:
    """Start a JsonLineServer and return (server, record)."""
    tmp_path = Path("/tmp/ac_test_" + str(id(threading.current_thread())))
    tmp_path.mkdir(exist_ok=True)
    sock_path = tmp_path / "ac.sock"
    record: list[dict[str, Any]] = []
    if handler_fn is None:
        handler_fn = _handler_factory(record)
    server = JsonLineServer(sock_path, handler_fn, mode=0o600)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, record


def _client_from_server(server: Any) -> AivaultClient:
    """Build an AivaultClient pointing at the server's socket."""
    return AivaultClient(path=server.server_address)


def test_read_sends_job_read_and_returns_answer_without_ok() -> None:
    """Read sends the correct op and returns the answer without ok."""
    server, record = _start_server()
    client = _client_from_server(server)
    result = client.read(DataClass.INTERNAL, "notes/a.md")
    assert len(record) == 1
    assert record[0] == {"op": "job.read", "cls": "internal", "rel": "notes/a.md"}
    assert "ok" not in result
    assert result == {"rel": "notes/a.md", "text": "hello"}
    server.shutdown()
    server.server_close()


def test_list_sends_job_list_with_folder() -> None:
    """List sends the correct op and fields."""
    server, record = _start_server()
    client = _client_from_server(server)
    result = client.list(DataClass.PUBLIC, "inbox")
    assert record[0] == {"op": "job.list", "cls": "public", "folder": "inbox"}
    assert "ok" not in result
    server.shutdown()
    server.server_close()


def test_search_sends_job_search_with_query_and_limit() -> None:
    """Search sends the correct op and fields."""
    server, record = _start_server()
    client = _client_from_server(server)
    result = client.search(DataClass.RESTRICTED, "hello", 10)
    assert record[0] == {"op": "job.search", "cls": "restricted", "query": "hello", "limit": 10}
    assert "ok" not in result
    server.shutdown()
    server.server_close()


def test_draft_sends_job_draft_with_name_and_text() -> None:
    """Draft sends the correct op and fields."""
    server, record = _start_server()
    client = _client_from_server(server)
    result = client.draft(DataClass.INTERNAL, "x.md", "body")
    assert record[0] == {"op": "job.draft", "cls": "internal", "name": "x.md", "text": "body"}
    assert "ok" not in result
    server.shutdown()
    server.server_close()


def test_cls_sent_as_public_internal_restricted() -> None:
    """Cls is sent as 'public', 'internal', 'restricted' for the three classes."""
    server, record = _start_server()
    client = _client_from_server(server)
    client.read(DataClass.PUBLIC, "a.md")
    client.read(DataClass.INTERNAL, "a.md")
    client.read(DataClass.RESTRICTED, "a.md")
    assert record[0]["cls"] == "public"
    assert record[1]["cls"] == "internal"
    assert record[2]["cls"] == "restricted"
    server.shutdown()
    server.server_close()


def test_answer_ok_false_raises_vault_call_error() -> None:
    """An answer with ok=False raises VaultCallError with code and message."""
    server, record = _start_server()

    def error_handler(uid: int, request: dict[str, Any]) -> dict[str, Any]:
        record.append(request)
        return {"ok": False, "error": "step_up_required", "message": "m"}

    server.server_close()
    sock_path = Path(server.server_address)
    server2 = JsonLineServer(sock_path, error_handler, mode=0o600)
    thread = threading.Thread(target=server2.serve_forever, daemon=True)
    thread.start()
    client = AivaultClient(path=sock_path)
    with pytest.raises(VaultCallError) as exc_info:
        client.read(DataClass.INTERNAL, "notes/a.md")
    assert exc_info.value.code == "step_up_required"
    assert exc_info.value.message == "m"
    server2.shutdown()
    server2.server_close()


def test_answer_ok_string_raises_vault_call_error() -> None:
    """An answer with ok='yes' (not True) raises VaultCallError."""
    server, record = _start_server()

    def string_ok_handler(uid: int, request: dict[str, Any]) -> dict[str, Any]:
        record.append(request)
        return {"ok": "yes"}

    server.server_close()
    sock_path = Path(server.server_address)
    server2 = JsonLineServer(sock_path, string_ok_handler, mode=0o600)
    thread = threading.Thread(target=server2.serve_forever, daemon=True)
    thread.start()
    client = AivaultClient(path=sock_path)
    with pytest.raises(VaultCallError):
        client.read(DataClass.INTERNAL, "notes/a.md")
    server2.shutdown()
    server2.server_close()


def test_nonexistent_socket_raises_vault_call_error_unavailable() -> None:
    """A socket path that does not exist raises VaultCallError with code 'unavailable'."""
    client = AivaultClient(path=Path("/tmp/ac_nonexistent_12345.sock"))
    with pytest.raises(VaultCallError) as exc_info:
        client.read(DataClass.INTERNAL, "notes/a.md")
    assert exc_info.value.code == "unavailable"


def test_write_draft_returns_rel() -> None:
    """AivaultDraftWriter.write_draft returns the answer's rel."""
    server, _record = _start_server()
    client = _client_from_server(server)
    writer = AivaultDraftWriter(client)
    result = writer.write_draft(DataClass.INTERNAL, "x.md", "t")
    assert result == "notes/a.md"
    server.shutdown()
    server.server_close()


def test_write_draft_propagates_vault_call_error() -> None:
    """A refusal from draft propagates out of write_draft as VaultCallError."""
    server, record = _start_server()

    def draft_error_handler(uid: int, request: dict[str, Any]) -> dict[str, Any]:
        record.append(request)
        return {"ok": False, "error": "refused", "message": "denied"}

    server.server_close()
    sock_path = Path(server.server_address)
    server2 = JsonLineServer(sock_path, draft_error_handler, mode=0o600)
    thread = threading.Thread(target=server2.serve_forever, daemon=True)
    thread.start()
    client = AivaultClient(path=sock_path)
    writer = AivaultDraftWriter(client)
    with pytest.raises(VaultCallError) as exc_info:
        writer.write_draft(DataClass.INTERNAL, "x.md", "t")
    assert exc_info.value.code == "refused"
    server2.shutdown()
    server2.server_close()
