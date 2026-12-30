"""Tests that LocalSpeech rejects unsupported or malformed audio before transcription."""

import base64
import struct
from unittest.mock import MagicMock

import pytest

from control_center.backends.errors import ConflictError
from control_center.contract.speech import Dictation, SpeakRequest


def _make_wav_header(frame_count: int = 16000) -> bytes:
    """Return minimal valid WAV bytes (16 kHz, mono, 16-bit)."""
    sample_bytes = 2
    num_channels = 1
    rate = 16000
    byte_rate = rate * num_channels * sample_bytes
    block_align = num_channels * sample_bytes
    data_size = frame_count * block_align
    riff_size = 4 + (8 + 8) + (8 + data_size)  # WAVE + fmt + data
    fmt_chunk = struct.pack(
        "<HHIIHH",
        1,  # PCM
        num_channels,
        rate,
        byte_rate,
        block_align,
        16,
    )
    return (
        b"RIFF"
        + struct.pack("<I", riff_size)
        + b"WAVE"
        + b"fmt "
        + struct.pack("<I", 16)
        + fmt_chunk
        + b"data"
        + struct.pack("<I", data_size)
        + b"\x00" * data_size
    )


def _good_base64_wav(frame_count: int = 16000) -> str:
    """Return a valid base64-encoded WAV."""
    return base64.b64encode(_make_wav_header(frame_count)).decode()


def _malformed_base64() -> str:
    """Return a string that is not valid base64."""
    return "not-valid-base64!!!"


def _bad_padding_base64() -> str:
    """Return base64 with wrong padding."""
    return base64.b64encode(b"hello").decode().rstrip("=") + "X"


def _valid_base64_non_wav() -> str:
    """Return valid base64 that decodes to plain text, not WAV."""
    return base64.b64encode(b"just some text").decode()


def _malformed_wav_base64() -> str:
    """Return valid base64 that decodes to a malformed WAV."""
    # RIFF with wrong chunk order
    return base64.b64encode(
        b"RIFF\x00\x00\x00\x00WAVEdata\x00\x00\x00\x00\x00\x00\x00\x00"
    ).decode()


def _import_local_speech():
    """Import LocalSpeech inside a helper so it only fails when called."""
    from control_center.backends.local_speech import LocalSpeech

    return LocalSpeech


class TestSttNotSetUp:
    """With stt=None, any Dictation raises ConflictError mentioning not set up."""

    def test_dictation_raises_conflict_error(self):
        """stt=None causes ConflictError with 'not set up' in the message."""
        LocalSpeech = _import_local_speech()
        agent = LocalSpeech(tts=MagicMock(), stt=None)
        d = Dictation(audio_base64=_good_base64_wav())
        with pytest.raises(ConflictError, match="not set up"):
            agent.handle_dictation(d)

    def test_error_reason_mentions_not_set_up(self):
        """The ConflictError reason mentions the stt is not set up."""
        LocalSpeech = _import_local_speech()
        agent = LocalSpeech(tts=MagicMock(), stt=None)
        d = Dictation(audio_base64=_good_base64_wav())
        try:
            agent.handle_dictation(d)
        except ConflictError as exc:
            assert "not set up" in str(exc)


class TestBase64Errors:
    """With a spy fake stt, invalid base64 is rejected with ConflictError."""

    def test_invalid_base64_rejected(self):
        """Non-base64 input raises ConflictError without calling stt or tts."""
        LocalSpeech = _import_local_speech()
        stt_spy = MagicMock()
        tts_spy = MagicMock()
        agent = LocalSpeech(tts=tts_spy, stt=stt_spy)
        d = Dictation(audio_base64=_malformed_base64())
        with pytest.raises(ConflictError):
            agent.handle_dictation(d)
        stt_spy.assert_not_called()
        tts_spy.assert_not_called()

    def test_bad_padding_rejected(self):
        """Wrong base64 padding raises ConflictError without calling stt or tts."""
        LocalSpeech = _import_local_speech()
        stt_spy = MagicMock()
        tts_spy = MagicMock()
        agent = LocalSpeech(tts=tts_spy, stt=stt_spy)
        d = Dictation(audio_base64=_bad_padding_base64())
        with pytest.raises(ConflictError):
            agent.handle_dictation(d)
        stt_spy.assert_not_called()
        tts_spy.assert_not_called()


class TestMalformedAudio:
    """Valid base64 containing malformed WAV is rejected with ConflictError."""

    def test_valid_base64_non_wav_rejected(self):
        """Valid base64 decoding to plain text raises ConflictError."""
        LocalSpeech = _import_local_speech()
        stt_spy = MagicMock()
        tts_spy = MagicMock()
        agent = LocalSpeech(tts=tts_spy, stt=stt_spy)
        d = Dictation(audio_base64=_valid_base64_non_wav())
        with pytest.raises(ConflictError):
            agent.handle_dictation(d)
        stt_spy.assert_not_called()
        tts_spy.assert_not_called()

    def test_malformed_wav_rejected(self):
        """Malformed WAV bytes raise ConflictError without calling stt or tts."""
        LocalSpeech = _import_local_speech()
        stt_spy = MagicMock()
        tts_spy = MagicMock()
        agent = LocalSpeech(tts=tts_spy, stt=stt_spy)
        d = Dictation(audio_base64=_malformed_wav_base64())
        with pytest.raises(ConflictError):
            agent.handle_dictation(d)
        stt_spy.assert_not_called()
        tts_spy.assert_not_called()


class TestErrorOmitsInput:
    """Error messages and logs must not contain the raw input data."""

    def test_error_omits_audio_data(self):
        """ConflictError reason does not contain the audio base64 content."""
        LocalSpeech = _import_local_speech()
        stt_spy = MagicMock()
        tts_spy = MagicMock()
        agent = LocalSpeech(tts=tts_spy, stt=stt_spy)
        d = Dictation(audio_base64=_malformed_base64())
        try:
            agent.handle_dictation(d)
        except ConflictError as exc:
            assert _malformed_base64() not in str(exc)

    def test_speak_request_uses_text(self):
        """SpeakRequest works normally with a valid tts function."""
        LocalSpeech = _import_local_speech()
        tts_spy = MagicMock(return_value=b"audio")
        agent = LocalSpeech(tts=tts_spy, stt=MagicMock())
        req = SpeakRequest(text="hello")
        result = agent.handle_speak(req)
        assert result is not None
        tts_spy.assert_called_once()
