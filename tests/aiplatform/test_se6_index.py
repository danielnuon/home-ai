"""Tests for the seed_git helper (decision se6b)."""

import os
import sys
from pathlib import Path
from subprocess import CalledProcessError
from typing import Any
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq


def _make_call(stdout: str = "", returncode: int = 0) -> MagicMock:
    """Return a MagicMock that mimics subprocess.CompletedProcess."""
    proc = MagicMock()
    proc.returncode = returncode
    proc.stdout = stdout
    proc.stderr = b""
    return proc


def test_seed_git_argument_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git passes the exact argument list with spaces."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setenv("AIPLATFORM_QUEUE_EXPORT", "/tmp/export")
    captured: list[list[str]] = []

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        captured.append(cmd)
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status", "--porcelain")
    assert len(captured) == 1
    assert captured[0] == ["git", "-C", str(repo), "status", "--porcelain"]


def test_seed_git_default_empty_stdin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git passes stdin=``''`` when no stdin argument is given."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        assert kwargs["input"] == ""
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")


def test_seed_git_custom_stdin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git passes the provided stdin value."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        assert kwargs["input"] == "patch data\n"
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "apply", "--cached", "-", stdin="patch data\n")


def test_seed_git_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git sets timeout=60."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        assert kwargs["timeout"] == 60
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")


def test_seed_git_error_propagation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git raises CalledProcessError when git fails."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()

    def fail_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        raise CalledProcessError(1, cmd, output="", stderr=b"error")

    monkeypatch.setattr("subprocess.run", fail_run)
    with pytest.raises(CalledProcessError):
        tq.seed_git(repo, index, "status")


def test_seed_git_unstripped_stdout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git returns stdout unchanged, without stripping."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    expected = " line1\n line2\n"

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = expected
        return proc

    monkeypatch.setattr("subprocess.run", capture_run)
    result = tq.seed_git(repo, index, "status")
    assert result == expected


def test_seed_git_preserves_dummy_env_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git preserves a dummy environment key not in the overrides."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setenv("AIPLATFORM_QUEUE_EXPORT", "/tmp/export")
    captured_env: dict[str, str] = {}

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        captured_env.update(kwargs["env"])
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")
    assert captured_env["AIPLATFORM_QUEUE_EXPORT"] == "/tmp/export"


def test_seed_git_all_seven_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git sets all seven environment overrides."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    captured_env: dict[str, str] = {}

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        captured_env.update(kwargs["env"])
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")
    assert captured_env["GIT_INDEX_FILE"] == str(index)
    assert captured_env["GIT_AUTHOR_NAME"] == "queue"
    assert captured_env["GIT_COMMITTER_NAME"] == "queue"
    assert captured_env["GIT_AUTHOR_EMAIL"] == "queue@localhost"
    assert captured_env["GIT_COMMITTER_EMAIL"] == "queue@localhost"
    assert captured_env["GIT_AUTHOR_DATE"] == "2026-01-01T00:00:00Z"
    assert captured_env["GIT_COMMITTER_DATE"] == "2026-01-01T00:00:00Z"


def test_seed_git_no_os_environ_mutation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git does not mutate os.environ."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    before = dict(os.environ)

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")
    after = dict(os.environ)
    assert before == after


def test_seed_git_capture_output_and_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git uses capture_output=True and text=True."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    captured_kwargs: dict[str, Any] = {}

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        captured_kwargs.update(kwargs)
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")
    assert captured_kwargs["capture_output"] is True
    assert captured_kwargs["text"] is True


def test_seed_git_no_shell_true(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """seed_git never passes shell=True."""
    index = tmp_path / "idx"
    repo = tmp_path / "repo"
    repo.mkdir()
    captured_kwargs: dict[str, Any] = {}

    def capture_run(cmd: list[str], **kwargs: Any) -> MagicMock:
        captured_kwargs.update(kwargs)
        return _make_call(stdout="")

    monkeypatch.setattr("subprocess.run", capture_run)
    tq.seed_git(repo, index, "status")
    assert captured_kwargs.get("shell") is not True
