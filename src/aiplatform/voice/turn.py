"""Turn-based speech routing with primary/fallback transcribe.

Provides ``dictate`` which attempts transcription via a primary service
and retries once via a fallback service on transient failures.
"""

from collections.abc import Callable

from aiplatform.voice.speech import transcribe


def dictate(
    audio_path: str,
    primary: Callable[..., str],
    fallback: Callable[..., str],
) -> str:
    """Transcribe *audio_path* using *primary*, retrying once with *fallback*.

    Calls ``transcribe(audio_path, primary)`` first.  On ``TimeoutError`` or
    ``ConnectionError`` the call is retried once with ``transcribe(audio_path,
    fallback)``.  All other exceptions from *primary* and all exceptions from
    *fallback* are propagated unchanged.

    Args:
        audio_path: Path to a WAV/FLAC audio file.
        primary: Callable used as the runner for the primary transcribe attempt.
        fallback: Callable used as the runner for the fallback transcribe attempt.

    Returns:
        The transcribed text string.

    Raises:
        FileNotFoundError: If *audio_path* does not exist.
        TimeoutError: If both primary and fallback raise ``TimeoutError``.
        ConnectionError: If both primary and fallback raise ``ConnectionError``.
        Exception: Any other exception from *primary* or *fallback* is propagated.
    """  # noqa: DOC502 transcribe raises them
    try:
        return transcribe(audio_path, primary)
    except (TimeoutError, ConnectionError):
        return transcribe(audio_path, fallback)
