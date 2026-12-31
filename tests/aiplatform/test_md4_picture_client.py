"""Tests for ImageClient."""

import http.server
import json
import socket
import threading
from typing import Any

import pytest

from aiplatform.inference.image_client import (
    ImageClient,
    ImagesRefused,
    ImagesUnavailable,
)


class _RecordingHandler(http.server.BaseHTTPRequestHandler):
    """A simple HTTP handler that records requests and returns scripted responses."""

    recorded: dict[str, Any] | None = None
    response_status: int = 200
    response_body: bytes = b""
    response_json: dict[str, Any] | None = None
    request_count: int = 0

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass  # suppress logging

    def do_GET(self) -> None:
        self._record("GET")
        self._send()

    def do_POST(self) -> None:
        self._record("POST")
        self._send()

    def _record(self, method: str) -> None:
        _RecordingHandler.request_count += 1
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else b""
        _RecordingHandler.recorded = {
            "method": method,
            "path": self.path,
            "headers": dict(self.headers),
            "body": body,
        }

    def _send(self) -> None:
        if self.response_json is not None:
            body = json.dumps(self.response_json).encode()
        else:
            body = self.response_body
        self.send_response(self.response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _Server:
    """Wrapper around a threaded HTTP server on a random port."""

    def __init__(self) -> None:
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._port: int = 0

    def start(self) -> int:
        """Start the server and return its port."""
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RecordingHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self._server = server
        self._thread = thread
        self._port = port
        return port

    def stop(self) -> None:
        """Stop the server."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
        _RecordingHandler.recorded = None
        _RecordingHandler.request_count = 0


@pytest.fixture()
def server() -> _Server:
    """Start a test HTTP server and shut it down after the test."""
    s = _Server()
    s.start()
    yield s
    s.stop()


@pytest.fixture()
def client(server: _Server) -> ImageClient:
    """Create an ImageClient pointing at the test server."""
    return ImageClient(token="test-token", port=server._port)


def _set_response(
    status: int,
    json_body: dict[str, Any] | None = None,
    raw_body: bytes | None = None,
) -> None:
    """Set the test server's response."""
    _RecordingHandler.response_status = status
    _RecordingHandler.response_json = json_body
    _RecordingHandler.response_body = raw_body if raw_body is not None else b""


def _set_response_raw(status: int, raw_body: bytes) -> None:
    """Set the test server's response with raw bytes."""
    _RecordingHandler.response_status = status
    _RecordingHandler.response_json = None
    _RecordingHandler.response_body = raw_body


class TestLibrary:
    """Tests for the library method."""

    def test_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify library sends GET to the right path with correct headers."""
        _set_response(200, {"prompts": []})
        result = client.library()
        assert result == {"prompts": []}
        rec = _RecordingHandler.recorded
        assert rec["method"] == "GET"
        assert rec["path"] == "/v1/images/library"
        assert rec["headers"]["Authorization"] == "Bearer test-token"

    def test_404_gives_unavailable(self, client: ImageClient) -> None:
        """Verify 404 on library raises ImagesUnavailable."""
        _set_response(404)
        with pytest.raises(ImagesUnavailable):
            client.library()

    def test_401_gives_unavailable(self, client: ImageClient) -> None:
        """Verify 401 on library raises ImagesUnavailable."""
        _set_response(401)
        with pytest.raises(ImagesUnavailable):
            client.library()

    def test_500_gives_unavailable(self, client: ImageClient) -> None:
        """Verify 500 on library raises ImagesUnavailable."""
        _set_response(500)
        with pytest.raises(ImagesUnavailable):
            client.library()

    def test_redirect_no_second_request(self, client: ImageClient) -> None:
        """Verify 302 raises ImagesUnavailable with only one request."""
        _set_response(302)
        with pytest.raises(ImagesUnavailable):
            client.library()
        assert _RecordingHandler.request_count == 1

    def test_broken_json(self, client: ImageClient) -> None:
        """Verify broken JSON body raises ImagesUnavailable."""
        _set_response_raw(200, b"not json")
        with pytest.raises(ImagesUnavailable):
            client.library()

    def test_array_response(self, client: ImageClient) -> None:
        """Verify array response raises ImagesUnavailable."""
        _set_response_raw(200, b"[]")
        with pytest.raises(ImagesUnavailable):
            client.library()


class TestSubmit:
    """Tests for the submit method."""

    def test_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify submit sends POST to the right path with correct body."""
        _set_response(200, {"id": "img_0123456789abcdef"})
        result = client.submit({"prompt": "a cat"})
        assert result == "img_0123456789abcdef"
        rec = _RecordingHandler.recorded
        assert rec["method"] == "POST"
        assert rec["path"] == "/v1/images"
        assert rec["headers"]["Authorization"] == "Bearer test-token"
        body = json.loads(rec["body"])
        assert body == {"args": {"prompt": "a cat"}, "requested_by": "owner"}

    def test_bad_id(self, client: ImageClient) -> None:
        """Verify non-string id raises ImagesUnavailable."""
        _set_response(200, {"id": 5})
        with pytest.raises(ImagesUnavailable):
            client.submit({"prompt": "a cat"})


class TestChange:
    """Tests for the change method."""

    def test_cancel_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify cancel sends correct POST and returns cancelled value."""
        _set_response(200, {"cancelled": True})
        result = client.change("cancel", "img_0123456789abcdef")
        assert result is True
        rec = _RecordingHandler.recorded
        assert rec["method"] == "POST"
        assert rec["path"] == "/v1/images/cancel"
        body = json.loads(rec["body"])
        assert body == {"id": "img_0123456789abcdef"}

    def test_delete_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify delete sends correct POST and returns changed value."""
        _set_response(200, {"changed": True})
        result = client.change("delete", "img_0123456789abcdef")
        assert result is True
        rec = _RecordingHandler.recorded
        assert rec["method"] == "POST"
        assert rec["path"] == "/v1/images/delete"
        body = json.loads(rec["body"])
        assert body == {"id": "img_0123456789abcdef"}

    def test_restore_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify restore sends correct POST and returns changed value."""
        _set_response(200, {"changed": True})
        result = client.change("restore", "img_0123456789abcdef")
        assert result is True
        rec = _RecordingHandler.recorded
        assert rec["method"] == "POST"
        assert rec["path"] == "/v1/images/restore"
        body = json.loads(rec["body"])
        assert body == {"id": "img_0123456789abcdef"}

    def test_bad_what_raises(self, client: ImageClient) -> None:
        """Verify unknown change type raises ValueError."""
        with pytest.raises(ValueError):
            client.change("unknown", "img_0123456789abcdef")

    def test_bad_changed_value(self, client: ImageClient) -> None:
        """Verify non-bool changed value raises ImagesUnavailable."""
        _set_response(200, {"changed": "yes"})
        with pytest.raises(ImagesUnavailable):
            client.change("delete", "img_0123456789abcdef")


class TestPicture:
    """Tests for the picture method."""

    def test_sends_correct_request(self, client: ImageClient, server: _Server) -> None:
        """Verify picture sends GET to the right path with correct headers."""
        _set_response_raw(200, b"\x89PNG\r\n\x1a\n")
        result = client.picture("img_0123456789abcdef")
        assert result == b"\x89PNG\r\n\x1a\n"
        rec = _RecordingHandler.recorded
        assert rec["method"] == "GET"
        assert rec["path"] == "/v1/images/file/img_0123456789abcdef"
        assert rec["headers"]["Authorization"] == "Bearer test-token"

    def test_404_gives_refused(self, client: ImageClient) -> None:
        """Verify 404 on picture raises ImagesRefused."""
        _set_response(404)
        with pytest.raises(ImagesRefused):
            client.picture("img_0123456789abcdef")


class TestInvalidId:
    """Tests that invalid job ids never reach the server."""

    def test_invalid_ids_no_connection(self, client: ImageClient, server: _Server) -> None:
        """Invalid ids never reach the server."""
        for bad_id in ("../x", "img_0"):
            with pytest.raises(ImagesRefused):
                client.picture(bad_id)
            with pytest.raises(ImagesRefused):
                client.change("cancel", bad_id)
        # A valid id plus newline
        with pytest.raises(ImagesRefused):
            client.picture("img_0123456789abcdef\n")

    def test_invalid_ids_no_server_request(self, client: ImageClient, server: _Server) -> None:
        """Invalid ids should not trigger a server request."""
        rec_before = _RecordingHandler.request_count
        with pytest.raises(ImagesRefused):
            client.picture("../x")
        assert _RecordingHandler.request_count == rec_before


class TestResponses400:
    """Tests for 400 response handling."""

    def test_400_with_message(self, client: ImageClient) -> None:
        """Verify 400 with message string gives ImagesRefused with that message."""
        _set_response(400, {"message": "20 image jobs are already waiting"})
        with pytest.raises(ImagesRefused) as exc_info:
            client.submit({"prompt": "a cat"})
        assert "20 image jobs are already waiting" in str(exc_info.value)

    def test_400_with_array(self, client: ImageClient) -> None:
        """Verify 400 with array gives ImagesRefused with 'refused'."""
        _set_response_raw(400, b"[]")
        with pytest.raises(ImagesRefused) as exc_info:
            client.submit({"prompt": "a cat"})
        assert str(exc_info.value) == "refused"


class TestOverLimit:
    """Tests for response size limit."""

    def test_over_limit_gives_unavailable(self, client: ImageClient, server: _Server) -> None:
        """One byte over the limit gives ImagesUnavailable."""
        import aiplatform.inference.image_client as ic

        old_limit = ic.MAX_JSON
        ic.MAX_JSON = 4
        try:
            _set_response_raw(200, b"12345")  # 5 bytes, limit is 4
            with pytest.raises(ImagesUnavailable):
                client.library()
        finally:
            ic.MAX_JSON = old_limit


class TestClosedPort:
    """Tests for closed port handling."""

    def test_closed_port_gives_unavailable(self) -> None:
        """A closed port gives ImagesUnavailable, text doesn't hold the token."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        client = ImageClient(token="my-secret-token", port=port)
        with pytest.raises(ImagesUnavailable) as exc_info:
            client.library()
        assert "my-secret-token" not in str(exc_info.value)
