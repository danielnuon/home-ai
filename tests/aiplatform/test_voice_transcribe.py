"""Tests for aiplatform.voice.speech.transcribe against an offline fake runner."""

from pathlib import Path

import pytest

from aiplatform.voice.speech import transcribe


def test_transcribe_calls_runner_with_exact_args(tmp_path: Path) -> None:
    """Assert exact (operation, original path) arguments are passed to the runner."""
    audio_file = tmp_path / "audio.wav"
    audio_file.write_bytes(b"dummy audio bytes")
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "transcribed text"

    result = transcribe(str(audio_file), fake_runner)
    assert result == "transcribed text"
    assert calls == [("transcribe", str(audio_file))]


def test_transcribe_unicode_and_whitespace_preservation(tmp_path: Path) -> None:
    """Unicode and whitespace in the runner result are preserved as-is."""
    audio_file = tmp_path / "unicode.wav"
    audio_file.write_bytes(b"dummy")
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "  café résumé  \n 日本語  "

    result = transcribe(str(audio_file), fake_runner)
    assert result == "  café résumé  \n 日本語  "


def test_transcribe_empty_result(tmp_path: Path) -> None:
    """An empty string result from the runner is returned unchanged."""
    audio_file = tmp_path / "empty.wav"
    audio_file.write_bytes(b"dummy")
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return ""

    result = transcribe(str(audio_file), fake_runner)
    assert result == ""


def test_transcribe_missing_path(tmp_path: Path) -> None:
    """A missing path raises FileNotFoundError before the runner is called."""
    missing = tmp_path / "nonexistent.wav"
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "should not reach here"

    with pytest.raises(FileNotFoundError):
        transcribe(str(missing), fake_runner)
    assert calls == []


def test_transcribe_directory_refused(tmp_path: Path) -> None:
    """A directory path is refused before the runner is called."""
    directory = tmp_path / "subdir"
    directory.mkdir()
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "should not reach here"

    with pytest.raises(FileNotFoundError):
        transcribe(str(directory), fake_runner)
    assert calls == []


def test_transcribe_propagates_runner_exception(tmp_path: Path) -> None:
    """The same exception raised by the runner is propagated."""
    audio_file = tmp_path / "fake.wav"
    audio_file.write_bytes(b"dummy")

    def fake_runner(operation: str, path: str) -> str:
        raise RuntimeError("bridge error")

    with pytest.raises(RuntimeError, match="bridge error"):
        transcribe(str(audio_file), fake_runner)


def test_transcribe_relative_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Transcribe works with a relative path when cwd is changed."""
    audio_file = tmp_path / "relative.wav"
    audio_file.write_bytes(b"dummy")
    monkeypatch.chdir(tmp_path)
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "relative result"

    result = transcribe("relative.wav", fake_runner)
    assert result == "relative result"
    assert calls == [("transcribe", "relative.wav")]


def test_transcribe_absolute_path(tmp_path: Path) -> None:
    """Transcribe works with an absolute path."""
    audio_file = tmp_path / "absolute.wav"
    audio_file.write_bytes(b"dummy")
    calls: list[tuple] = []

    def fake_runner(operation: str, path: str) -> str:
        calls.append((operation, path))
        return "absolute result"

    result = transcribe(str(audio_file), fake_runner)
    assert result == "absolute result"
    assert calls == [("transcribe", str(audio_file))]
