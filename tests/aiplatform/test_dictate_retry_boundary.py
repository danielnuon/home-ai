"""Tests for dictate retry boundary behavior."""

from pathlib import Path

import pytest

from aiplatform.voice.turn import dictate


def test_fallback_value_error_propagates(tmp_path: Path) -> None:
    """Primary raises TimeoutError then fallback raises ValueError which propagates."""
    audio_file = tmp_path / "audio.wav"
    audio_file.write_bytes(b"dummy audio")

    primary_calls: list[tuple[str, str]] = []
    fallback_calls: list[tuple[str, str]] = []

    def primary_runner(operation: str, path: str) -> str:
        primary_calls.append((operation, path))
        raise TimeoutError("primary timeout")

    fallback_error = ValueError("fallback failed")

    def fallback_runner(operation: str, path: str) -> str:
        fallback_calls.append((operation, path))
        raise fallback_error

    with pytest.raises(ValueError, match="fallback failed"):
        dictate(str(audio_file), primary_runner, fallback_runner)

    assert primary_calls == [("transcribe", str(audio_file))]
    assert fallback_calls == [("transcribe", str(audio_file))]
