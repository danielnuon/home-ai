"""Tests for the speak function in src/aiplatform/voice/speech.py."""

import pytest

from aiplatform.voice.speech import speak


def test_speak_returns_runner_bytes():
    """Runner returns b'000102' for ('speak', 'hi', 'en-US-1')."""

    def runner(*args):
        return b"\x00\x01\x02"

    result = speak("hi", "en-US-1", runner)
    assert result == b"\x00\x01\x02"


def test_speak_returns_empty_bytes():
    """A runner that returns b'' (empty bytes) is returned as-is."""

    def runner(*args):
        return b""

    result = speak("hello", "en-US-1", runner)
    assert result == b""


def test_speak_raises_valueerror_on_empty_text():
    """ValueError is raised when text is empty."""
    with pytest.raises(ValueError):
        speak("", "en-US-1", lambda *args: b"")


def test_speak_raises_valueerror_on_empty_voice():
    """ValueError is raised when voice is empty."""
    with pytest.raises(ValueError):
        speak("hello", "", lambda *args: b"")


def test_speak_reraises_runner_exception():
    """A runner that raises RuntimeError('tts error') re-raises it."""

    def runner(*args):
        raise RuntimeError("tts error")

    with pytest.raises(RuntimeError, match="tts error"):
        speak("hello", "en-US-1", runner)
