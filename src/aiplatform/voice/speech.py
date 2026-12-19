"""Voice interface: speech-to-text and text-to-speech for Brain chat.

Provides ``transcribe`` (push-to-talk audio → text) and ``speak`` (text → audio bytes)
through a runner that abstracts the Mac bridge and Kokoro TTS container.
Tests use fakes; no network is called.

"""

from collections.abc import Callable
from pathlib import Path
from typing import Any, NoReturn


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def transcribe(audio_path: str, runner: Callable[..., Any]) -> str:
    """Transcribe audio at *audio_path* to text via the Mac bridge runner.

    The runner is called with ``("transcribe", audio_path)``; its string result is
    returned as is.  If the runner raises, the exception is re-raised.

    Args:
        audio_path: Absolute or relative path to a WAV/FLAC audio file.
        runner: Callable that forwards the request to the Mac bridge.

    Returns:
        The transcribed text string.

    Raises:
        FileNotFoundError: If *audio_path* does not exist.
    """
    if not Path(audio_path).is_file():
        raise FileNotFoundError(audio_path)
    return runner("transcribe", audio_path)


def speak(text: str, voice: str, runner: Callable[..., Any]) -> bytes:
    """Synthesize *text* to audio bytes via Kokoro TTS through the runner.

    The runner is called with ``("speak", text, voice)`` and must return raw
    audio bytes (e.g. WAV or FLAC).  If the runner raises, the exception is
    re-raised.

    Args:
        text: The text to synthesize.
        voice: Kokoro voice identifier (e.g. ``"en-US-1"``).
        runner: Callable that forwards the request to the Kokoro container.

    Returns:
        Raw audio bytes.

    Raises:
        ValueError: If *text* or *voice* is empty.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = text, voice, runner
    _not_written("v2-voice-speech")
