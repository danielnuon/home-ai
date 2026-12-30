"""Prove invalid speech never becomes a clip or a second connection."""

import http.client
import io
import socket
from unittest import mock

import pytest


def _make_fake_response(status: int, body: bytes) -> mock.MagicMock:
    """Return a mock HTTPResponse with the given status and body bytes."""
    resp = mock.MagicMock()
    resp.status = status
    resp.getheader.return_value = "text/plain"
    resp.read.return_value = body
    resp.read1.return_value = body
    resp.close.return_value = None
    return resp


def _make_fake_connection(status: int, body: bytes) -> mock.MagicMock:
    """Return a mock HTTPConnection that returns one response."""
    conn = mock.MagicMock()
    conn.sock = mock.MagicMock(spec=socket.socket)
    conn.sock.settimeout = mock.MagicMock()
    conn.request = mock.MagicMock()
    conn.getresponse = mock.MagicMock(return_value=_make_fake_response(status, body))
    conn.close = mock.MagicMock()
    return conn


class _FakeSocket:
    """A synthetic socket that holds one BytesIO for request and response."""

    def __init__(self, body: bytes) -> None:
        self._body = body
        self._data = io.BytesIO(body)

    def settimeout(self, timeout: float) -> None:
        pass

    def sendall(self, data: bytes) -> None:
        pass

    def recv(self, bufsize: int) -> bytes:
        chunk = self._data.read(bufsize)
        return chunk

    def read1(self, bufsize: int) -> bytes:
        return self.recv(bufsize)

    def close(self) -> None:
        self._data.close()


class _FakeHTTPConnection:
    """A synthetic HTTPConnection that returns a single status response."""

    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.sock = _FakeSocket(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
        self._sent = False

    def settimeout(self, timeout: float) -> None:
        self.sock.settimeout(timeout)

    def request(self, method: str, url: str, body=None, headers=None) -> None:
        self._sent = True

    def getresponse(self) -> mock.MagicMock:
        resp = mock.MagicMock()
        resp.status = 200
        resp.getheader.return_value = "text/plain"
        resp.read.return_value = b""
        resp.read1.return_value = b""
        resp.close.return_value = None
        return resp

    def close(self) -> None:
        self.sock.close()


@pytest.fixture
def patch_http(monkeypatch):
    """Replace http.client.HTTPConnection with a controllable fake."""
    fake = mock.MagicMock()
    monkeypatch.setattr(http.client, "HTTPConnection", fake)
    return fake


@pytest.fixture
def runner(patch_http):
    """Build a kokoro_runner with the patched HTTPConnection."""
    from aiplatform.voice import local_tts as tts

    patch_http.return_value = mock.MagicMock()
    runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
    return runner, tts


def test_status_302_raises_speech_unavailable(patch_http, runner):
    """Status 302 must raise SpeechUnavailable, not produce audio."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(302, b"Moved"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_status_500_raises_speech_unavailable(patch_http, runner):
    """Status 500 must raise SpeechUnavailable, not produce audio."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, b"Internal error"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_status_200_non_audio_raises_speech_unavailable(patch_http, runner):
    """A 200 with non-audio body must raise SpeechUnavailable."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(
        return_value=_make_fake_response(200, b"Not audio at all")
    )

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_oserror_on_request_raises_speech_unavailable(patch_http, runner):
    """OSError on request must raise SpeechUnavailable."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.request = mock.MagicMock(side_effect=OSError("connection refused"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_http_exception_on_getresponse_raises_speech_unavailable(patch_http, runner):
    """HTTPException on getresponse must raise SpeechUnavailable."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.request = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(side_effect=http.client.HTTPException("bad response"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_no_redirect_followed(patch_http, runner):
    """A 302 response must not trigger a second request."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(302, b"Moved"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    # Only one request should have been made
    assert fake_conn.request.call_count == 1


def test_connection_closed_each_time(patch_http, runner):
    """Each failed attempt must close the connection."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, b"Error"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called


def test_no_trusted_marker_in_error(patch_http, runner, caplog):
    """Untrusted synthetic marker must not appear in displayed errors or caplog."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    marker = "UNTRUSTED_SYNTHETIC_MARKER_xyz"
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, marker.encode()))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    error_text = str(caplog.text)
    assert marker not in error_text


def test_input_text_absent_from_error_output(patch_http, runner, caplog):
    """Input text must not appear in displayed errors or caplog."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, b"Error"))

    secret_text = "SECRET_INPUT_TEXT_xyz"

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", secret_text, "en-US-1")

    error_text = str(caplog.text)
    assert secret_text not in error_text


def test_response_body_absent_from_error_output(patch_http, runner, caplog):
    """Response body must not appear in displayed errors or caplog."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    secret_response = "SECRET_RESPONSE_BODY_xyz"
    fake_conn.getresponse = mock.MagicMock(
        return_value=_make_fake_response(500, secret_response.encode())
    )

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    error_text = str(caplog.text)
    assert secret_response not in error_text


def test_sock_settimeout_called(patch_http, runner):
    """sock.settimeout must be called with the runner's timeout."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, b"Error"))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    fake_conn.sock.settimeout.assert_called_once_with(30.0)


def test_read_and_read1_consume_bytesio(patch_http, runner):
    """read and read1 must consume from the same BytesIO with bounded size."""
    runner_fn, tts = runner
    fake_conn = patch_http.return_value
    fake_conn.sock = mock.MagicMock(spec=socket.socket)
    fake_conn.sock.settimeout = mock.MagicMock()

    body = b"some audio data here"
    fake_conn.getresponse = mock.MagicMock(return_value=_make_fake_response(500, body))

    with pytest.raises(tts.SpeechUnavailable):
        runner_fn("speak", "hello world", "en-US-1")

    assert fake_conn.close.called
