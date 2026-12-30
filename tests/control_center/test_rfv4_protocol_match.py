"""Tests that the mock speech backend matches the speech contract types.

Verifies parameter kinds via ``get_type_hints``, deterministic transcript
output across different dummy inputs, and identical audio clips regardless
of input text.
"""

import base64
import tempfile
from typing import get_type_hints

import pytest

from control_center.backends.mock.speech import MockSpeech
from control_center.contract.speech import (
    Dictation,
    SpeakRequest,
    SpokenReply,
    Transcript,
)


@pytest.fixture()
def speech() -> MockSpeech:
    """A fresh mock speech instance."""
    return MockSpeech()


# ---------------------------------------------------------------------------
# Contract type / parameter checks
# ---------------------------------------------------------------------------


def test_dictation_has_audio_base64_str() -> None:
    """Dictation must expose a single ``audio_base64: str`` field."""
    hints = get_type_hints(Dictation)
    assert hints == {"audio_base64": str}


def test_transcript_has_text_str() -> None:
    """Transcript must expose a single ``text: str`` field."""
    hints = get_type_hints(Transcript)
    assert hints == {"text": str}


def test_speak_request_has_text_str() -> None:
    """SpeakRequest must expose a single ``text: str`` field."""
    hints = get_type_hints(SpeakRequest)
    assert hints == {"text": str}


def test_spoken_reply_has_clips_list_str() -> None:
    """SpokenReply must expose a single ``clips: list[str]`` field."""
    hints = get_type_hints(SpokenReply)
    assert hints == {"clips": list[str]}


def test_speak_returns_spoken_reply(speech: MockSpeech) -> None:
    """speak must return a SpokenReply instance."""
    body = SpeakRequest(text="hello")
    result = speech.speak(body)
    assert isinstance(result, SpokenReply)


def test_transcribe_returns_transcript(speech: MockSpeech) -> None:
    """transcribe must return a Transcript instance."""
    body = Dictation(audio_base64="dGVzdA==")
    result = speech.transcribe(body)
    assert isinstance(result, Transcript)


# ---------------------------------------------------------------------------
# Deterministic transcript across different inputs
# ---------------------------------------------------------------------------


def test_transcript_is_same_for_different_audio(speech: MockSpeech) -> None:
    """Different audio payloads must yield the same transcript."""
    expected = Transcript(text="Remind me to water the plants.")
    for audio in [
        "dGVzdA==",
        "YW5vdGhlcg==",
        "eWV0YW5vdGhlcg==",
    ]:
        assert speech.transcribe(Dictation(audio_base64=audio)) == expected


# ---------------------------------------------------------------------------
# Identical audio for different speak inputs, no reflected details
# ---------------------------------------------------------------------------


def test_speak_audio_is_same_for_different_text(speech: MockSpeech) -> None:
    """Different text inputs must yield the same audio clip."""
    clips: list[str] = []
    for text in [
        "hello",
        "world",
        "a" * 5000,
        "🎵 music 🎶",
    ]:
        reply = speech.speak(SpeakRequest(text=text))
        clips.append(reply.clips[0])
    assert all(c == clips[0] for c in clips)


def test_speak_audio_contains_no_text_reflection(speech: MockSpeech) -> None:
    """Audio clip must not contain the input text as a substring."""
    for text in ["SECRET", "password123", "Alice"]:
        reply = speech.speak(SpeakRequest(text=text))
        assert text not in reply.clips[0]


# ---------------------------------------------------------------------------
# Independent reference: generate up to 100 examples via temp files
# ---------------------------------------------------------------------------


def test_100_deterministic_transcripts(speech: MockSpeech) -> None:
    """Generate 100 dummy dictations from temp files; all must match."""
    expected = Transcript(text="Remind me to water the plants.")
    with tempfile.TemporaryDirectory() as tmpdir:
        for i in range(100):
            path = f"{tmpdir}/audio_{i}.wav"
            with open(path, "w") as f:
                f.write(f"dummy-audio-{i}")
            with open(path, "rb") as f:
                audio_b64 = base64.b64encode(f.read()).decode("ascii")
            assert speech.transcribe(Dictation(audio_base64=audio_b64)) == expected


def test_100_identical_speak_clips(speech: MockSpeech) -> None:
    """Generate 100 speak requests; all clips must be identical."""
    with tempfile.TemporaryDirectory() as tmpdir:
        clips: list[str] = []
        for i in range(100):
            path = f"{tmpdir}/text_{i}.txt"
            with open(path, "w") as f:
                f.write(f"input-text-{i}")
            with open(path) as f:
                text = f.read()
            reply = speech.speak(SpeakRequest(text=text))
            clips.append(reply.clips[0])
        assert all(c == clips[0] for c in clips)
