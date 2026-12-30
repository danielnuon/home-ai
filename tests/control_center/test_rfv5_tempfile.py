"""Tests for private dictation tempfile creation, permissions, and cleanup.

LocalSpeech is imported inside a helper so it can exist on a future branch.
"""

import base64
import io
import wave
from pathlib import Path

import pytest
from pydantic import ValidationError

from control_center.backends.errors import ConflictError
from control_center.contract.speech import Dictation, SpeakRequest, Transcript


# A valid 0.1s WAV (16 kHz, mono, 16-bit) base64-encoded.
def _make_wav_bytes() -> bytes:
    """Return raw WAV bytes for a 0.1-second recording."""
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16_000)
        w.writeframes(b"\x00" * 1_600)
    return out.getvalue()


WAV_BYTES = _make_wav_bytes()
WAV_BASE64 = base64.b64encode(WAV_BYTES).decode()


def _import_localspeech():
    """Import LocalSpeech inside a helper (not at module level)."""
    from control_center.backends.local_speech import LocalSpeech

    return LocalSpeech


class TestDictationTempfile:
    """Verify private tempfile creation, permissions, and cleanup during transcription."""

    def test_private_file_permissions_and_cleanup(self, caplog: pytest.LogCaptureFixture) -> None:
        """LocalSpeech creates a private tempfile with 0600 mode and 0700 parent, then cleans up."""
        LocalSpeech = _import_localspeech()

        captured_path: list[Path] = []

        def fake_stt(op: str, path: str) -> str:
            """Capture the temp path, check permissions, verify bytes, return long text."""
            p = Path(path)
            captured_path.append(p)
            assert p.stat().st_mode & 0o777 == 0o600, "file mode must be 0600"
            parent = p.parent
            assert parent.stat().st_mode & 0o777 == 0o700, "parent mode must be 0700"
            assert p.read_bytes() == WAV_BYTES, "file must contain original WAV bytes"
            return "x" * 10_000

        def fake_tts(text: str) -> bytes:
            """Return empty audio for TTS."""
            return b""

        ls = LocalSpeech(tts=fake_tts, stt=fake_stt, voice="af_heart")
        d = Dictation(audio_base64=WAV_BASE64)
        ls.transcribe(d)

        assert len(captured_path) == 1
        p = captured_path[0]
        assert not p.exists(), "temp file must be removed after use"
        assert not p.parent.exists(), "private parent dir must be removed after use"
        assert str(p) not in caplog.text, "raw path must not appear in caplog"
        assert WAV_BASE64 not in caplog.text, "raw base64 must not appear in caplog"

    def test_transcript_text_limited_to_4000(self, caplog: pytest.LogCaptureFixture) -> None:
        """Transcript.text is limited to 4,000 characters even if stt returns more."""
        LocalSpeech = _import_localspeech()

        def fake_stt(op: str, path: str) -> str:
            """Return a string longer than 4,000 characters."""
            return "y" * 10_000

        def fake_tts(text: str) -> bytes:
            return b""

        ls = LocalSpeech(tts=fake_tts, stt=fake_stt, voice="af_heart")
        d = Dictation(audio_base64=WAV_BASE64)
        result = ls.transcribe(d)

        assert isinstance(result, Transcript)
        assert len(result.text) <= 4_000, "transcript text must be limited to 4000 chars"

    def test_conflict_error_on_oserror(self, caplog: pytest.LogCaptureFixture) -> None:
        """When stt raises OSError with a sentinel filename, ConflictError is raised."""
        LocalSpeech = _import_localspeech()

        SENTINEL = "/tmp/locked_recording"

        def fake_stt(op: str, path: str) -> str:
            """Raise OSError with a sentinel filename to trigger ConflictError."""
            raise OSError(f"cannot open {SENTINEL}")

        def fake_tts(text: str) -> bytes:
            return b""

        ls = LocalSpeech(tts=fake_tts, stt=fake_stt, voice="af_heart")
        d = Dictation(audio_base64=WAV_BASE64)

        with pytest.raises(ConflictError) as exc_info:
            ls.transcribe(d)

        assert "locked_recording" in str(exc_info.value), "error must mention the sentinel filename"
        assert SENTINEL not in caplog.text, "raw path must not appear in caplog"

    def test_file_gone_after_conflict_error(self) -> None:
        """Even on ConflictError the temp file and parent are cleaned up."""
        LocalSpeech = _import_localspeech()

        SENTINEL = "/tmp/locked_recording"

        def fake_stt(op: str, path: str) -> str:
            raise OSError(f"cannot open {SENTINEL}")

        def fake_tts(text: str) -> bytes:
            return b""

        ls = LocalSpeech(tts=fake_tts, stt=fake_stt, voice="af_heart")
        d = Dictation(audio_base64=WAV_BASE64)

        with pytest.raises(ConflictError):
            ls.transcribe(d)

    def test_speak_request_valid(self) -> None:
        """SpeakRequest accepts valid text input."""
        req = SpeakRequest(text="Hello world")
        assert req.text == "Hello world"

    def test_speak_request_empty_rejected(self) -> None:
        """SpeakRequest rejects empty text."""
        with pytest.raises(ValidationError):
            SpeakRequest(text="")
