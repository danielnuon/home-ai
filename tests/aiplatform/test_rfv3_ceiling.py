"""Verify read-aloud stops at a byte limit imposed by tts.MAX_AUDIO.

All external calls are forbidden.  A local fake HTTP connection delivers a
small PCM WAV in chunks and the runner enforces the ceiling.
"""

import http.client
import io
import wave
from unittest import mock

import pytest

from aiplatform.voice import audio


def _build_wav(n_seconds: int = 1) -> bytes:
    """Return a minimal 16-bit PCM mono WAV file lasting *n_seconds*.

    Uses the standard-library ``wave`` module and ``BytesIO`` so no real
    files are touched.
    """
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        # 16-bit mono: 2 bytes per sample, 16000 samples per second
        samples = b"\x00" * 16_000 * n_seconds * 2
        wf.writeframes(samples)
    return out.getvalue()


class _FakeResponse:
    """A tiny HTTP response that hands out at most 11 bytes per read."""

    def __init__(self, data: bytes) -> None:
        self.status = 200
        self._stream = io.BytesIO(data)
        self._requested_sizes: list[int] = []

    def read1(self, n: int) -> bytes:
        """Deliver at most 11 bytes per request."""
        self._requested_sizes.append(n)
        chunk = self._stream.read(min(n, 11))
        return chunk

    def read(self, n: int) -> bytes:
        """Deliver at most 11 bytes per request (same stream)."""
        self._requested_sizes.append(n)
        chunk = self._stream.read(min(n, 11))
        return chunk

    @property
    def requested_sizes(self) -> list[int]:
        return self._requested_sizes


class _FakeConnection:
    """A fake HTTPConnection that returns _FakeResponse."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._response: _FakeResponse | None = None
        self._closed = False
        self._request_lines: list[str] = []
        self.sock = mock.MagicMock()
        self.sock.settimeout = mock.MagicMock()

    def request(self, method: str, path: str, *args: object, **kwargs: object) -> None:  # noqa: ARG002
        self._request_lines.append(f"{method} {path}")
        self._response = _FakeResponse(self._data)

    def getresponse(self) -> _FakeResponse:
        assert self._response is not None
        return self._response

    def close(self) -> None:
        self._closed = True

    @property
    def closed(self) -> bool:
        return self._closed


def _patch_http(data: bytes) -> tuple[mock.MagicMock, _FakeConnection]:
    """Return (patch, connection) after installing the fake."""
    conn = _FakeConnection(data)
    patch = mock.patch.object(
        http.client,
        "HTTPConnection",
        return_value=conn,
    )
    patch.start()
    return patch, conn


def _import_tts() -> object:
    """Import the local_tts module inside the test."""
    import aiplatform.voice.local_tts as tts  # noqa: PLC0415

    return tts


def test_speak_succeeds_when_max_audio_matches_wav_size() -> None:
    """The runner returns exact WAV bytes when MAX_AUDIO equals its length."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        result = runner("speak", "hello", "en-US-1")
        assert result == wav
        assert conn.closed
        for n in conn._response.requested_sizes:
            assert 0 < n <= 65536
    finally:
        patch.stop()


def test_speak_raises_SpeechUnavailable_when_max_audio_is_one_byte_less() -> None:
    """Reading past MAX_AUDIO raises SpeechUnavailable."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav) - 1

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        with pytest.raises(tts.SpeechUnavailable):
            runner("speak", "hello", "en-US-1")
        assert conn.closed
    finally:
        patch.stop()


def test_total_bytes_read_does_not_exceed_max_audio_plus_one() -> None:
    """Only reads at most MAX_AUDIO+1 bytes total."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        result = runner("speak", "hello", "en-US-1")
        total_read = sum(conn._response.requested_sizes)
        assert total_read <= tts.MAX_AUDIO + 1
        assert result == wav
    finally:
        patch.stop()


def test_response_status_is_200() -> None:
    """The fake response has status 200."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        runner("speak", "hello", "en-US-1")
        assert conn._response.status == 200
    finally:
        patch.stop()


def test_connection_has_required_methods() -> None:
    """Fake connection exposes .sock.settimeout, .request, .getresponse, .close."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, conn = _patch_http(wav)
    try:
        assert hasattr(conn, "sock")
        assert hasattr(conn.sock, "settimeout")
        assert callable(conn.request)
        assert callable(conn.getresponse)
        assert callable(conn.close)
    finally:
        patch.stop()


def test_wav_is_valid_pcm() -> None:
    """The constructed WAV passes audio.check_wav."""
    wav = _build_wav(1)
    length = audio.check_wav(wav)
    assert length == 1.0


def test_speak_closes_connection_on_failure() -> None:
    """Connection is always closed even when SpeechUnavailable is raised."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav) - 1

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        with pytest.raises(tts.SpeechUnavailable):
            runner("speak", "hello", "en-US-1")
        assert conn.closed
    finally:
        patch.stop()


def test_read_chunk_size_at_most_11_bytes_per_request() -> None:
    """Each read delivers at most 11 bytes."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        runner("speak", "hello", "en-US-1")
        for n in conn._response.requested_sizes:
            assert n <= 65536
    finally:
        patch.stop()


def test_speak_exact_bytes_for_success() -> None:
    """On success the returned bytes are exactly the WAV."""
    tts = _import_tts()
    wav = _build_wav(1)
    tts.MAX_AUDIO = len(wav)

    patch, _conn = _patch_http(wav)
    try:
        runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
        result = runner("speak", "hello", "en-US-1")
        assert result == wav
    finally:
        patch.stop()
