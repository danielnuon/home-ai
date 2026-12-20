"""Independent non-code job boundary checks with synthetic data and no real worker."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from aiplatform.jobs import __main__ as entry
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_job_command_flow import _make_persona, _make_spec


def _argv(tmp_path: Path) -> list[str]:
    """Use temporary files and no system services."""
    return [
        "--spec",
        str(tmp_path / "spec.md"),
        "--model-url",
        "http://127.0.0.1:42",
        "--personas",
        str(tmp_path / "personas"),
        "--socket",
        str(tmp_path / "missing.sock"),
    ]


@pytest.mark.parametrize(
    "bad",
    [
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
        "http://127.0.0.1:1234@elsewhere.invalid",
        "http://127.0.0.1:12/path",
        "http://127.0.0.1:42?other",
        "https://127.0.0.1:12",
        "http://localhost:23",
        "http://127.0.0.1:42\n",
        "http://127.0.0.1:",
    ],
)
def test_invalid_origin_precedes_connection(monkeypatch: pytest.MonkeyPatch, bad: str) -> None:
    """A hostname must not be obtained by reinterpreting a loopback prefix."""
    connect = Mock(side_effect=AssertionError)
    monkeypatch.setattr(entry.http.client, "HTTPConnection", connect)
    with pytest.raises(ValueError):
        entry.ShimModel(bad, "synthetic").complete([], max_tokens=50)
    connect.assert_not_called()


@pytest.mark.parametrize("port", [1, 65535])
def test_worker_contract_and_bounded_read(monkeypatch: pytest.MonkeyPatch, port: int) -> None:
    """Use one authenticated local request and strip private worker markup."""
    connect = Mock()
    monkeypatch.setattr(entry.http.client, "HTTPConnection", connect)
    conn = connect.return_value
    reply = conn.getresponse.return_value
    reply.status = 200
    reply.read.return_value = json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "content": "  <think>hidden</think>\n<think>also hidden</think>\n Draft. "
                    }
                }
            ]
        }
    ).encode()
    messages = [{"role": "user", "content": "hello"}]
    model = entry.ShimModel(f"http://127.0.0.1:{port}", "test-key")
    assert model.complete(messages, max_tokens=123) == "Draft."
    connect.assert_called_once_with("127.0.0.1", port, timeout=600)
    args = conn.request.call_args
    assert args.args == ("POST", "/v1/chat/completions")
    assert json.loads(args.kwargs["body"]) == {
        "model": "local",
        "messages": messages,
        "stream": False,
        "max_tokens": 123,
    }
    assert args.kwargs["headers"] == {
        "Content-Type": "application/json",
        "Authorization": "Bearer test-key",
    }
    reply.read.assert_called_once_with(2_097_153)
    conn.close.assert_called_once()


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"null",
        b'{"choices":{}}',
        b'{"choices":[]}',
        b'{"choices":[null]}',
        b'{"choices":[{"message":{"content":42}}]}',
        b'{"choices":[{"message":{"content":"<think>unfinished"}}]}',
        b'{"choices":[{"message":{"content":"too long"}}]}' + b" " * 2_097_152,
    ],
    ids=[
        "empty",
        "list",
        "null",
        "mapping",
        "no-choice",
        "bad-choice",
        "number",
        "truncated",
        "oversize",
    ],
)
def test_bad_reply_is_not_drafted(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    """Always close the fake connection and omit the key from errors."""
    connect = Mock()
    monkeypatch.setattr(entry.http.client, "HTTPConnection", connect)
    response = connect.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = raw
    with pytest.raises(RuntimeError) as error:
        entry.ShimModel("http://127.0.0.1:42", "canary").complete([], max_tokens=1)
    assert "canary" not in str(error.value)
    connect.return_value.close.assert_called_once()


def test_http_errors_are_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither an error reply nor the worker exception can carry user text into the queue."""
    connect = Mock()
    monkeypatch.setattr(entry.http.client, "HTTPConnection", connect)
    response = connect.return_value.getresponse.return_value
    response.status = 503
    model = entry.ShimModel("http://127.0.0.1:42", "canary")
    with pytest.raises(RuntimeError):
        model.complete([], max_tokens=1)
    response.read.assert_not_called()
    connect.return_value.request.side_effect = OSError("canary")
    with pytest.raises(RuntimeError) as error:
        model.complete([], max_tokens=1)
    assert "canary" not in str(error.value)
    assert connect.return_value.close.call_count == 2


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("job: draft", "job: draft\njob: summarize"),
        ("id: j-flow-1", "id: [other]"),
        ("persona: home-admin", "persona: ../home-admin"),
        ("id: j-flow-1", "id: a/b"),
        ("id: j-flow-1", "id: " + "a" * 65),
        ("## Instructions", "## Instructions\nhello\n## Instructions"),
    ],
)
def test_reject_ambiguous_specs(tmp_path: Path, before: str, after: str) -> None:
    """An ambiguous request must never select a different persona or task."""
    spec = _make_spec(tmp_path, "draft", "internal", []).read_text()
    with pytest.raises(ValueError):
        entry.parse_spec(spec.replace(before, after))


@pytest.mark.parametrize(
    "problem", ["persona-link", "read-grant", "draft-grant", "class", "count", "kind"]
)
def test_preflight_precedes_any_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str, capsys
) -> None:
    """Check all policy and quota boundaries before reading or starting a worker."""
    persona = _make_persona(tmp_path)
    if problem == "persona-link":
        dest = persona.rename(tmp_path / "home-admin.md")
        persona.symlink_to(dest)
    if problem.endswith("grant"):
        remaining = "notes.draft" if problem == "read-grant" else "notes.read"
        persona.write_text(persona.read_text().replace("notes.read, notes.draft", remaining))
    if problem == "class":
        persona.write_text(persona.read_text().replace("class_max: internal", "class_max: public"))
    _make_spec(
        tmp_path,
        "code" if problem == "kind" else "draft",
        "internal",
        [("public", "notes/a.md")] * (21 if problem == "count" else 1),
    )
    monkeypatch.setenv(entry.MODEL_KEY_ENV, "test-key")
    client = Mock(side_effect=AssertionError)
    monkeypatch.setattr(entry, "AivaultClient", client)
    assert entry.main(_argv(tmp_path)) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False
    client.assert_not_called()


@pytest.mark.parametrize("rel", ["../secrets.md", "inbox-untrusted/a.md", "/notes/a.md", ".hidden"])
def test_last_invalid_path_prevents_first_read(rel: str) -> None:
    """All relative paths are checked up front."""
    client = Mock()
    with pytest.raises(ValueError):
        entry.fetch_inputs(
            client, DataClass.INTERNAL, [("public", "notes/a.md"), ("internal", rel)]
        )
    client.read.assert_not_called()


def test_bad_vault_response_rejected() -> None:
    """An empty or substituted payload cannot be treated as note data."""
    client = Mock()
    for answer in ({}, {"text": 42}, {"text": "x", "rel": "notes/b.md"}):
        client.read.return_value = answer
        with pytest.raises(ValueError):
            entry.fetch_inputs(client, DataClass.PUBLIC, [("public", "notes/a.md")])


def test_runtime_diagnostics_do_not_echo_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """Do not copy arbitrary service messages to either output stream."""
    _make_persona(tmp_path)
    _make_spec(tmp_path, "draft", "internal", [("internal", "notes/a.md")])
    monkeypatch.setenv(entry.MODEL_KEY_ENV, "test-key")
    client = Mock()
    client.return_value.read.side_effect = entry.VaultCallError("bad_request", "test-key\nPRIVATE")
    monkeypatch.setattr(entry, "AivaultClient", client)
    assert entry.main(_argv(tmp_path)) == 1
    client.assert_called_once_with(tmp_path / "missing.sock")
    client.return_value.read.assert_called_once_with(DataClass.INTERNAL, "notes/a.md")
    output = capsys.readouterr()
    assert not output.err
    assert "test-key" not in output.out and "PRIVATE" not in output.out
    assert len(output.out.splitlines()) == 1
    assert json.loads(output.out)["ok"] is False
