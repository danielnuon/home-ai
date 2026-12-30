"""Tests for the MockSpeech backend.

Validates the fixed transcription text, the single-clip WAV result,
known-zero samples, duration from ``check_wav``, strict base64 encoding,
and deterministic replies.
"""

import base64
import io
import wave

import pytest

from aiplatform.voice.audio import check_wav
from control_center.backends.mock.speech import MockSpeech
from control_center.contract.speech import Dictation, SpeakRequest


class TestMockSpeechTranscribe:
    """Tests for MockSpeech.transcribe."""

    def test_fixed_text(self):
        """The transcription always returns the expected text."""
        mock = MockSpeech()
        result = mock.transcribe(Dictation(audio_base64="dGVzdA=="))
        assert result.text == "Remind me to water the plants."

    def test_ignores_input(self):
        """Different input payloads produce the same output."""
        mock = MockSpeech()
        r1 = mock.transcribe(Dictation(audio_base64="abc"))
        r2 = mock.transcribe(Dictation(audio_base64="xyz"))
        assert r1.text == r2.text


class TestMockSpeechSpeak:
    """Tests for MockSpeech.speak."""

    def test_single_clip(self):
        """speak returns exactly one clip."""
        mock = MockSpeech()
        result = mock.speak(SpeakRequest(text="hello"))
        assert len(result.clips) == 1

    def test_clip_is_valid_base64(self):
        """The clip decodes from strict base64 without padding issues."""
        mock = MockSpeech()
        result = mock.speak(SpeakRequest(text="hello"))
        clip = result.clips[0]
        # Must be valid ASCII base64
        decoded = base64.b64decode(clip)
        assert isinstance(decoded, bytes)

    def test_clip_is_wav(self):
        """The decoded clip is a valid WAV file accepted by check_wav."""
        mock = MockSpeech()
        result = mock.speak(SpeakRequest(text="hello"))
        clip = result.clips[0]
        wav_bytes = base64.b64decode(clip)
        duration = check_wav(wav_bytes)
        assert duration == pytest.approx(0.1, abs=0.001)

    def test_zero_samples(self):
        """The WAV contains only silence (zero-valued samples)."""
        mock = MockSpeech()
        result = mock.speak(SpeakRequest(text="hello"))
        clip = result.clips[0]
        wav_bytes = base64.b64decode(clip)
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            frames = wf.readframes(wf.getnframes())
        assert all(b == 0 for b in frames)

    def test_deterministic(self):
        """Multiple calls return identical clips."""
        mock = MockSpeech()
        r1 = mock.speak(SpeakRequest(text="hello"))
        r2 = mock.speak(SpeakRequest(text="world"))
        assert r1.clips == r2.clips

    def test_wav_properties(self):
        """The WAV has the correct mono 16-bit PCM 16 kHz properties."""
        mock = MockSpeech()
        result = mock.speak(SpeakRequest(text="hello"))
        clip = result.clips[0]
        wav_bytes = base64.b64decode(clip)
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 16_000
