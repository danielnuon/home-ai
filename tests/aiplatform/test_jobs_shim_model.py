"""Tests for ShimModel.complete in aiplatform.jobs.__main__."""

import http.server
import json
import threading
from contextlib import contextmanager
from typing import ClassVar

import pytest

from aiplatform.jobs.__main__ import ShimModel


class _Handler(http.server.BaseHTTPRequestHandler):
    """Record the request and return a canned response."""

    captured: ClassVar[dict] = {}
    status: int = 200
    body: str = json.dumps({"choices": [{"message": {"content": "ok"}}]})

    def do_POST(self):
        _Handler.captured = {
            "path": self.path,
            "headers": dict(self.headers),
            "body": self.rfile.read(int(self.headers["Content-Length"])),
        }
        self.send_response(_Handler.status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(_Handler.body.encode())

    def log_message(self, fmt, *args):
        pass  # silence logs


@contextmanager
def _serve(handler_cls):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield server
    finally:
        server.shutdown()


@pytest.fixture(autouse=True)
def _reset_handler():
    _Handler.captured = {}
    _Handler.status = 200
    _Handler.body = json.dumps({"choices": [{"message": {"content": "ok"}}]})


def _make_model(url="http://127.0.0.1:8080"):
    return ShimModel(url=url, key="test-key", model="test-model")


def _json_response(content: str, status: int = 200) -> str:
    return json.dumps({"choices": [{"message": {"content": content}}]})


def test_post_body_and_headers():
    """Sends POST to /v1/chat/completions with the bearer header and the JSON body."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert _Handler.captured["path"] == "/v1/chat/completions"
        headers = _Handler.captured["headers"]
        assert headers["Authorization"] == "Bearer test-key"
        body = json.loads(_Handler.captured["body"])
        assert body["model"] == "test-model"
        assert body["messages"] == [{"role": "user", "content": "hi"}]
        assert body["max_tokens"] == 10
        assert body["stream"] is False


def test_content_stripped_and_think_removed():
    """Returns the content stripped; a leading block is removed."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.body = _json_response("  hello world  ")
        result = model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert result == "hello world"


def test_think_block_removed():
    """A leading block is removed."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.body = _json_response("\nhello world")
        result = model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert result == "hello world"


def test_status_500_raises():
    """Status 500 raises RuntimeError, and the key never appears in the message."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.status = 500
        _Handler.body = "error"
        with pytest.raises(RuntimeError) as exc:
            model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert "test-key" not in str(exc.value)


def test_non_json_body_raises():
    """Non-JSON body raises RuntimeError, and the key never appears in the message."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.body = "not json"
        with pytest.raises(RuntimeError) as exc:
            model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert "test-key" not in str(exc.value)


def test_missing_choices_raises():
    """Missing choices raises RuntimeError, and the key never appears in the message."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.body = json.dumps({"choices": []})
        with pytest.raises(RuntimeError) as exc:
            model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert "test-key" not in str(exc.value)


def test_non_string_content_raises():
    """Non-string content raises RuntimeError, and the key never appears in the message."""
    with _serve(_Handler) as server:
        port = server.server_address[1]
        model = _make_model(f"http://127.0.0.1:{port}")
        _Handler.body = json.dumps({"choices": [{"message": {"content": 42}}]})
        with pytest.raises(RuntimeError) as exc:
            model.complete([{"role": "user", "content": "hi"}], max_tokens=10)
        assert "test-key" not in str(exc.value)


def test_invalid_url_http_example():
    """url='http://example.com:1' raises ValueError and the server gets no request."""
    with pytest.raises(ValueError) as exc:
        _make_model("http://example.com:1").complete(
            [{"role": "user", "content": "hi"}], max_tokens=10
        )
    assert "test-key" not in str(exc.value)
    assert _Handler.captured == {}


def test_invalid_url_https_127():
    """url='https://127.0.0.1:1' raises ValueError and the server gets no request."""
    with pytest.raises(ValueError) as exc:
        _make_model("https://127.0.0.1:1").complete(
            [{"role": "user", "content": "hi"}], max_tokens=10
        )
    assert "test-key" not in str(exc.value)
    assert _Handler.captured == {}
