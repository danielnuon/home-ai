"""Tests for aiplatform.voice.speech.speak with a fixed loopback Kokoro TTS request.

Verifies the exact HTTP POST, WAV audio payload, host/port, and that
HTTP_PROXY is ignored.
"""

import http.client
import io
import json
import wave
from typing import Any
from unittest import mock


def _make_wav(data: bytes) -> bytes:
    """Build a minimal valid WAV file from raw PCM bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(data)
    return buf.getvalue()


class _FakeResponse:
    """A fake HTTP response that serves WAV bytes from a BytesIO."""

    def __init__(self, wav_bytes: bytes) -> None:
        """Start with the WAV payload."""
        self._stream = io.BytesIO(wav_bytes)
        self.status = 200

    def read1(self, amt: int = -1) -> bytes:
        """Read from the same BytesIO as read."""
        return self._stream.read(amt)

    def read(self, amt: int = -1) -> bytes:
        """Read from the same BytesIO as read1."""
        return self._stream.read(amt)

    def getheader(self, name: str, default: str | None = None) -> str | None:
        """Return a header value."""
        if name.lower() == "content-type":
            return "application/json"
        return default


class _FakeConnection:
    """A fake HTTPConnection that records the request and returns a WAV response."""

    def __init__(self, host: str, port: int, **kwargs: Any) -> None:  # noqa: ANN401
        """Start with the host and port."""
        self.host = host
        self.port = port
        self._close_count = 0
        self._request_line: str | None = None
        self._request_path: str | None = None
        self._request_body: bytes | None = None
        self._request_headers: dict[str, str] = {}

    def settimeout(self, seconds: float) -> None:
        """No-op timeout."""

    def request(
        self,
        method: str,
        url: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Record the request details."""
        self._request_line = method
        self._request_path = url
        self._request_body = body
        self._request_headers = headers or {}

    def getresponse(self) -> _FakeResponse:
        """Return the fake WAV response."""
        return _FakeResponse(self._wav_bytes)

    def close(self) -> None:
        """Count the close."""
        self._close_count += 1

    @property
    def close_count(self) -> int:
        """How many times close was called."""
        return self._close_count

    def set_wav_payload(self, wav_bytes: bytes) -> None:
        """Set the WAV payload that getresponse will return."""
        self._wav_bytes = wav_bytes


def _fake_http_factory(fake: _FakeConnection):
    """Return a factory function that always yields *fake*."""

    def _inner(host: str, port: int, **kwargs: Any) -> _FakeConnection:  # noqa: ANN401
        fake.host = host
        fake.port = port
        return fake

    return _inner


def test_kokoro_speak_request() -> None:
    """Verify exact audio, one close, host 127.0.0.1 port 8123, one POST with correct JSON."""
    import aiplatform.voice.local_tts as tts  # noqa: PLC0415

    from aiplatform.voice import speech  # noqa: PLC0415

    # Build a valid WAV payload (1 second of silence at 16 kHz, 16-bit mono)
    wav_bytes = _make_wav(b"\x00" * 16_000 * 1 * 2)

    # Create the fake connection
    fake_conn = _FakeConnection("127.0.0.1", 8123)
    fake_conn.set_wav_payload(wav_bytes)

    # Monkeypatch http.client.HTTPConnection and set HTTP_PROXY to ignore
    with (
        mock.patch.object(
            http.client,
            "HTTPConnection",
            _fake_http_factory(fake_conn),
        ),
        mock.patch.dict(
            "os.environ",
            {"HTTP_PROXY": "http://proxy.example.com:9999"},
        ),
    ):
        runner = tts.kokoro_runner(port=8123, timeout_s=30.0)
        result = speech.speak("Hello there", "af_heart", runner)

    # Check exact audio
    assert result == wav_bytes

    # Check one close
    assert fake_conn.close_count == 1

    # Check host and port
    assert fake_conn.host == "127.0.0.1"
    assert fake_conn.port == 8123

    # Check one POST /v1/audio/speech
    assert fake_conn._request_line == "POST"
    assert fake_conn._request_path == "/v1/audio/speech"

    # Check JSON body
    body = json.loads(fake_conn._request_body)
    assert body == {
        "model": "kokoro",
        "input": "Hello there",
        "voice": "af_heart",
        "response_format": "wav",
    }

    # Check Content-Type header
    assert fake_conn._request_headers.get("Content-Type") == "application/json"
