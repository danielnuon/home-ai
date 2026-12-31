"""Tests for aiplatform.voice.turn.dictate with primary/fallback routing."""

from pathlib import Path

import pytest

from aiplatform.voice.turn import dictate


def test_primary_success(tmp_path: Path) -> None:
    """Primary succeeds and returns the transcript."""
    audio_file = tmp_path / "audio.wav"
    audio_file.write_bytes(b"dummy audio")
    primary_calls: list[int] = []

    def primary_runner(operation: str, path: str) -> str:
        primary_calls.append(1)
        return "hello world"

    result = dictate(str(audio_file), primary_runner, lambda o, p: "fallback")
    assert result == "hello world"
    assert primary_calls == [1]


def test_primary_empty_result(tmp_path: Path) -> None:
    """Primary returns an empty string which is returned as-is."""
    audio_file = tmp_path / "empty.wav"
    audio_file.write_bytes(b"dummy")

    def primary_runner(operation: str, path: str) -> str:
        return ""

    result = dictate(str(audio_file), primary_runner, lambda o, p: "fallback")
    assert result == ""


def test_primary_whitespace_result(tmp_path: Path) -> None:
    """Primary returns whitespace which is returned as-is."""
    audio_file = tmp_path / "ws.wav"
    audio_file.write_bytes(b"dummy")

    def primary_runner(operation: str, path: str) -> str:
        return "   "

    result = dictate(str(audio_file), primary_runner, lambda o, p: "fallback")
    assert result == "   "


def test_primary_timeout_fallback_succeeds(tmp_path: Path) -> None:
    """Primary TimeoutError triggers one fallback retry."""
    audio_file = tmp_path / "timeout.wav"
    audio_file.write_bytes(b"dummy")
    primary_calls: list[int] = []
    fallback_calls: list[int] = []

    def primary_runner(operation: str, path: str) -> str:
        primary_calls.append(1)
        raise TimeoutError("bridge timed out")

    def fallback_runner(operation: str, path: str) -> str:
        fallback_calls.append(1)
        return "fallback transcript"

    result = dictate(str(audio_file), primary_runner, fallback_runner)
    assert result == "fallback transcript"
    assert primary_calls == [1]
    assert fallback_calls == [1]


def test_primary_connection_error_fallback_succeeds(tmp_path: Path) -> None:
    """Primary ConnectionError triggers one fallback retry."""
    audio_file = tmp_path / "conn.wav"
    audio_file.write_bytes(b"dummy")
    primary_calls: list[int] = []
    fallback_calls: list[int] = []

    def primary_runner(operation: str, path: str) -> str:
        primary_calls.append(1)
        raise ConnectionError("bridge unreachable")

    def fallback_runner(operation: str, path: str) -> str:
        fallback_calls.append(1)
        return "fallback transcript"

    result = dictate(str(audio_file), primary_runner, fallback_runner)
    assert result == "fallback transcript"
    assert primary_calls == [1]
    assert fallback_calls == [1]


def test_primary_nonretryable_propagated(tmp_path: Path) -> None:
    """Non-retryable exception from primary is propagated, fallback not called."""
    audio_file = tmp_path / "error.wav"
    audio_file.write_bytes(b"dummy")
    fallback_calls: list[int] = []

    def primary_runner(operation: str, path: str) -> str:
        raise RuntimeError("bridge error")

    def fallback_runner(operation: str, path: str) -> str:
        fallback_calls.append(1)
        return "fallback"

    with pytest.raises(RuntimeError, match="bridge error"):
        dictate(str(audio_file), primary_runner, fallback_runner)
    assert fallback_calls == []


def test_both_failing(tmp_path: Path) -> None:
    """Both primary and fallback raise TimeoutError; fallback exception propagates."""
    audio_file = tmp_path / "both.wav"
    audio_file.write_bytes(b"dummy")

    def primary_runner(operation: str, path: str) -> str:
        raise TimeoutError("primary timeout")

    def fallback_runner(operation: str, path: str) -> str:
        raise TimeoutError("fallback timeout")

    with pytest.raises(TimeoutError, match="fallback timeout"):
        dictate(str(audio_file), primary_runner, fallback_runner)


def test_absent_input(tmp_path: Path) -> None:
    """Missing audio file raises FileNotFoundError before any runner call."""
    missing = tmp_path / "nonexistent.wav"
    calls: list[int] = []

    def primary_runner(operation: str, path: str) -> str:
        calls.append(1)
        return "should not reach"

    with pytest.raises(FileNotFoundError):
        dictate(str(missing), primary_runner, lambda o, p: "fallback")
    assert calls == []


def test_fallback_connection_error_propagated(tmp_path: Path) -> None:
    """Fallback ConnectionError is propagated when primary also fails."""
    audio_file = tmp_path / "both_conn.wav"
    audio_file.write_bytes(b"dummy")

    def primary_runner(operation: str, path: str) -> str:
        raise TimeoutError("primary timeout")

    def fallback_runner(operation: str, path: str) -> str:
        raise ConnectionError("fallback unreachable")

    with pytest.raises(ConnectionError, match="fallback unreachable"):
        dictate(str(audio_file), primary_runner, fallback_runner)


def test_exact_arguments_passed(tmp_path: Path) -> None:
    """Exact (operation, path) arguments are passed to both runners."""
    audio_file = tmp_path / "args.wav"
    audio_file.write_bytes(b"dummy")
    primary_calls: list[tuple] = []
    fallback_calls: list[tuple] = []

    def primary_runner(operation: str, path: str) -> str:
        primary_calls.append((operation, path))
        raise TimeoutError("timeout")

    def fallback_runner(operation: str, path: str) -> str:
        fallback_calls.append((operation, path))
        return "result"

    dictate(str(audio_file), primary_runner, fallback_runner)
    assert primary_calls == [("transcribe", str(audio_file))]
    assert fallback_calls == [("transcribe", str(audio_file))]
