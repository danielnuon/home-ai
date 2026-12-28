"""Tests for error hiding in aiplatform.jobs.suggest.main.

Offline synthetic tests that stub AivaultClient and ShimModel, guard
socket.connect, and verify that error text, keys, titles and paths are
never printed on stdout or stderr.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from unittest.mock import Mock

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.jobs import __main__ as jobs_main
from aiplatform.jobs.suggest import main

# Unique synthetic marker that must never appear in any output.
_MARKER = "synth-private-marker-xk9z"


@pytest.fixture()
def persona_dir(tmp_path: Path) -> Path:
    """Copy the po-1-atlas persona into the test directory."""
    dest = tmp_path / "po-1-atlas.md"
    dest.write_text(Path("personas/po-1-atlas.md").read_text(encoding="utf-8"))
    return tmp_path


@pytest.fixture()
def spec_path(tmp_path: Path, persona_dir: Path) -> Path:
    """Write a valid spec and return its path."""
    spec = (
        "---\nid: example\njob: suggest\npersona: po-1-atlas\n"
        "data_class: internal\ntitle: Test Job\n---\n\n"
        "## Instructions\n\nThis is test text for the spec."
    )
    path = tmp_path / "spec.md"
    path.write_text(spec, encoding="utf-8")
    return path


def _run_suggest_main(
    tmp_path: Path,
    spec_path: Path,
    persona_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    socket_path: Path | None = None,
) -> int:
    """Invoke suggest.main and return the exit status."""
    argv = [
        "--spec",
        str(spec_path),
        "--model-url",
        "http://127.0.0.1:1",
        "--personas",
        str(persona_dir),
    ]
    if socket_path is not None:
        argv.extend(["--socket", str(socket_path)])
    return main(argv)


def _assert_error_output(capsys: pytest.CaptureFixture[str]) -> dict:
    """Assert exactly one JSON error line with no marker, title or path."""
    captured = capsys.readouterr()
    lines = captured.out.strip().split("\n")
    assert len(lines) == 1, f"Expected exactly one line, got {len(lines)}"
    result = json.loads(lines[0])
    assert result["ok"] is False
    assert result["error"] == "Atlas couldn't look for suggestions. Check the local services."
    assert _MARKER not in captured.out
    assert _MARKER not in captured.err
    assert "Test Job" not in captured.out
    assert "Test Job" not in captured.err
    assert "made-up-key" not in captured.out
    assert "made-up-key" not in captured.err
    return result


def _stub_client_and_model(monkeypatch: pytest.MonkeyPatch, fake_client) -> None:
    """Replace AivaultClient and ShimModel with fakes."""
    monkeypatch.setattr("aiplatform.jobs.suggest.AivaultClient", lambda *a, **kw: fake_client)
    fake_model = Mock()
    monkeypatch.setattr("aiplatform.jobs.__main__.ShimModel", lambda *a, **kw: fake_model)


def _guard_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guard socket.socket.connect so it never actually connects."""

    def _no_connect(self, *args, **kwargs):
        raise OSError("guard: no real socket")

    monkeypatch.setattr(socket.socket, "connect", _no_connect)


class TestVaultCallError:
    """Test that VaultCallError from candidates is hidden."""

    def test_candidates_raises_vault_call_error(
        self,
        tmp_path: Path,
        spec_path: Path,
        persona_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """VaultCallError from candidates gives hidden error output."""
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "made-up-key-abc123")

        fake_client = Mock()
        fake_client.candidates.side_effect = VaultCallError("offline", _MARKER)
        _stub_client_and_model(monkeypatch, fake_client)
        _guard_socket(monkeypatch)

        socket_path = tmp_path / "socket"
        exit_code = _run_suggest_main(tmp_path, spec_path, persona_dir, monkeypatch, socket_path)

        assert exit_code == 1
        _assert_error_output(capsys)
        assert not fake_client.suggest.called


class TestOSError:
    """Test that OSError from candidates is hidden."""

    def test_candidates_raises_os_error(
        self,
        tmp_path: Path,
        spec_path: Path,
        persona_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """OSError from candidates gives hidden error output."""
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "made-up-key-abc123")

        fake_client = Mock()
        fake_client.candidates.side_effect = OSError(_MARKER)
        _stub_client_and_model(monkeypatch, fake_client)
        _guard_socket(monkeypatch)

        socket_path = tmp_path / "socket"
        exit_code = _run_suggest_main(tmp_path, spec_path, persona_dir, monkeypatch, socket_path)

        assert exit_code == 1
        _assert_error_output(capsys)
        assert not fake_client.suggest.called


class TestRuntimeError:
    """Test that RuntimeError from model.complete is hidden."""

    def test_model_complete_raises_runtime_error(
        self,
        tmp_path: Path,
        spec_path: Path,
        persona_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """RuntimeError from model.complete gives hidden error output."""
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "made-up-key-abc123")

        fake_client = Mock()
        fake_client.candidates.return_value = [
            {
                "rule": "watch",
                "cls": "internal",
                "rel": "notes/watch.md",
                "title": "Watch Title",
                "area": "daily",
                "detail": "Watch detail",
            }
        ]
        fake_client.read.return_value = "Watch text here"
        _stub_client_and_model(monkeypatch, fake_client)
        monkeypatch.setattr(
            "aiplatform.jobs.__main__.ShimModel",
            lambda *a, **kw: fake_client,
        )
        _guard_socket(monkeypatch)

        socket_path = tmp_path / "socket"
        exit_code = _run_suggest_main(tmp_path, spec_path, persona_dir, monkeypatch, socket_path)

        assert exit_code == 1
        _assert_error_output(capsys)
        assert not fake_client.suggest.called


class TestInvalidJSON:
    """Test that invalid JSON from model.complete is hidden."""

    def test_model_complete_invalid_json(
        self,
        tmp_path: Path,
        spec_path: Path,
        persona_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Invalid JSON from model.complete gives hidden error output."""
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "made-up-key-abc123")

        fake_client = Mock()
        fake_client.candidates.return_value = [
            {
                "rule": "watch",
                "cls": "internal",
                "rel": "notes/watch.md",
                "title": "Watch Title",
                "area": "daily",
                "detail": "Watch detail",
            }
        ]
        fake_client.read.return_value = "Watch text here"
        _stub_client_and_model(monkeypatch, fake_client)
        fake_model = Mock()
        fake_model.complete.return_value = f'{{"bad": "{_MARKER}"}}'
        monkeypatch.setattr("aiplatform.jobs.__main__.ShimModel", lambda *a, **kw: fake_model)
        _guard_socket(monkeypatch)

        socket_path = tmp_path / "socket"
        exit_code = _run_suggest_main(tmp_path, spec_path, persona_dir, monkeypatch, socket_path)

        assert exit_code == 1
        _assert_error_output(capsys)
        assert not fake_client.suggest.called
