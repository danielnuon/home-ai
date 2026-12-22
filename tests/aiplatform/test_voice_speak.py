"""Tests for the speak function in src/aiplatform/voice/speech.py."""

import pytest

from aiplatform.voice.speech import speak


def test_speak_calls_runner_with_exact_args():
    """Runner is called with ('speak', text, voice) and returns the same bytes."""
    text = "hello café"
    voice = "en-US-1"
    expected = b"\x00\x01\x02"
    calls: list[tuple] = []

    def runner(*args):
        calls.append(args)
        return expected

    result = speak(text, voice, runner)
    assert result is expected
    assert calls == [("speak", text, voice)]


def test_speak_returns_empty_bytes():
    """A runner that returns b'' (empty bytes) is returned as-is."""

    def runner(*args):
        return b""

    result = speak("hello", "en-US-1", runner)
    assert result == b""


def test_speak_raises_valueerror_on_empty_text():
    """ValueError is raised when text is empty and mentions text."""
    calls: list[tuple] = []

    def runner(*args):
        calls.append(args)
        return b""

    with pytest.raises(ValueError, match="text"):
        speak("", "en-US-1", runner)
    assert calls == []


def test_speak_raises_valueerror_on_empty_voice():
    """ValueError is raised when voice is empty and mentions voice."""
    calls: list[tuple] = []

    def runner(*args):
        calls.append(args)
        return b""

    with pytest.raises(ValueError, match="voice"):
        speak("hello", "", runner)
    assert calls == []


def test_speak_reraises_runner_exception():
    """A runner that raises RuntimeError('tts error') re-raises it."""

    def runner(*args):
        raise RuntimeError("tts error")

    with pytest.raises(RuntimeError, match="tts error"):
        speak("hello", "en-US-1", runner)
