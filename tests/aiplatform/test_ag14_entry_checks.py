"""Tests for aiplatform.jobs.suggest.main(argv) entry checks (spec v2 section 15.2).

All tests invoke main with --spec, --personas (empty temp folder), --model-url
http://127.0.0.1:1, and --socket. AivaultClient, ShimModel.complete and
socket.socket.connect are patched to prevent real connections.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from aiplatform.jobs import __main__ as jobs_main
from aiplatform.jobs import suggest as suggest_mod


def _write_spec(
    tmp_path: Path,
    persona_name: str,
    job_kind: str = "suggest",
    data_class: str = "internal",
    instructions: str = "Test instructions.",
) -> Path:
    """Write a minimal job spec file and return its path."""
    spec = (
        f"---\nid: example\njob: {job_kind}\npersona: {persona_name}\n"
        f"data_class: {data_class}\ntitle: Test Job\n---\n\n"
        f"## Instructions\n\n{instructions}"
    )
    path = tmp_path / "spec.md"
    path.write_text(spec, encoding="utf-8")
    return path


def _write_persona(tmp_path: Path, persona_name: str, class_max: str = "internal") -> Path:
    """Write a minimal persona file and return its path."""
    persona = (
        f"---\nid: {persona_name}\nname: Test Persona\nprofile: P01\n"
        f"class_max: {class_max}\n"
        f"grants: [notes.draft, notes.list, notes.read, notes.search]\n"
        f"model_family: CONVERSE\nburst: false\n---\n\n"
        f"You are a test persona."
    )
    path = tmp_path / f"{persona_name}.md"
    path.write_text(persona, encoding="utf-8")
    return path


def _run_main(  # noqa: PLR0913,PLR0917
    tmp_path: Path,
    spec_path: Path,
    personas_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    model_url: str = "http://127.0.0.1:1",
    model_key: str | None = "test-key-123",
    socket_path: Path | None = None,
) -> int:
    """Invoke suggest.main with the given arguments and return the exit status."""
    argv = ["--spec", str(spec_path), "--model-url", model_url, "--personas", str(personas_dir)]
    if socket_path is not None:
        argv.extend(["--socket", str(socket_path)])
    if model_key is not None:
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, model_key)
    return suggest_mod.main(argv)


class TestSuccessEmptyCandidates:
    """Test the happy path with empty candidates and no completions or offers."""

    def test_success_empty_candidates(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Empty candidates response yields ok true with all counts zero."""
        # Copy the real persona
        real_persona = Path("personas/po-1-atlas.md")
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        persona_dest = persona_dir / "po-1-atlas.md"
        persona_dest.write_text(real_persona.read_text(encoding="utf-8"), encoding="utf-8")

        spec_path = _write_spec(tmp_path, "po-1-atlas")

        # Stub AivaultClient
        mock_client = mock.MagicMock()
        mock_client.candidates.return_value = {"candidates": [], "watch": ""}
        mock_client.suggest.return_value = {"stored": 0, "left_out": 0}

        monkeypatch.setattr(suggest_mod, "AivaultClient", mock_client)

        # Stub ShimModel
        mock_model = mock.MagicMock()

        monkeypatch.setattr(jobs_main, "ShimModel", mock_model)

        # Guard socket.socket.connect
        mock_socket = mock.MagicMock()
        monkeypatch.setattr("socket.socket", mock_socket)

        exit_code = _run_main(
            tmp_path, spec_path, persona_dir, monkeypatch, socket_path=tmp_path / "sock"
        )

        assert exit_code == 0
        captured = capsys.readouterr()
        lines = captured.out.strip().split("\n")
        assert len(lines) == 1, f"Expected exactly one line, got {len(lines)}"
        result = json.loads(lines[0])
        assert result == {
            "ok": True,
            "stored": 0,
            "left_out": 0,
            "candidates": 0,
        }
        assert captured.err == ""
        # No key on either stream
        assert "test-key" not in captured.out
        assert "test-key" not in captured.err
        # No input text on either stream
        assert "test instructions" not in captured.out
        assert "test instructions" not in captured.err


class TestMissingKeyPublicPersona:
    """Test with a missing key, public data class, and a symlink persona."""

    def test_missing_key_public_symlink(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Missing key with public persona and symlink yields error exit 1."""
        # Create a public persona directory
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()

        # Write a public persona
        _write_persona(tmp_path, "po-2-public", class_max="public")
        persona_src = persona_dir / "po-2-public.md"
        persona_src.write_text(
            (
                "---\nid: po-2-public\nname: Public Persona\nprofile: P16\n"
                "class_max: public\ngrants: [notes.read]\nmodel_family: CONVERSE\n"
                "burst: false\n---\n\nYou are a public persona."
            ),
            encoding="utf-8",
        )

        # Create a symlink persona (valid linked content)
        link_target = persona_dir / "po-2-public.md"
        link_path = persona_dir / "po-1-atlas.md"
        link_path.symlink_to(link_target)

        # Write spec with persona po-1-atlas but data_class public
        spec = (
            "---\nid: example\njob: suggest\npersona: po-1-atlas\n"
            "data_class: public\ntitle: Test Job\n---\n\n"
            "## Instructions\n\nTest instructions."
        )
        spec_path = tmp_path / "spec.md"
        spec_path.write_text(spec, encoding="utf-8")

        # Ensure MODEL_KEY_ENV is not set
        monkeypatch.delenv(jobs_main.MODEL_KEY_ENV, raising=False)

        # Stub AivaultClient
        mock_client = mock.MagicMock()

        monkeypatch.setattr(suggest_mod, "AivaultClient", mock_client)

        # Stub ShimModel
        mock_model = mock.MagicMock()

        monkeypatch.setattr(jobs_main, "ShimModel", mock_model)

        # Guard socket.socket.connect
        mock_socket = mock.MagicMock()
        monkeypatch.setattr("socket.socket", mock_socket)

        exit_code = _run_main(
            tmp_path, spec_path, persona_dir, monkeypatch, socket_path=tmp_path / "sock"
        )

        assert exit_code == 1
        captured = capsys.readouterr()
        lines = captured.out.strip().split("\n")
        assert len(lines) == 1, f"Expected exactly one line, got {len(lines)}"
        result = json.loads(lines[0])
        assert result["ok"] is False
        assert result["error"] == "Atlas couldn't look for suggestions. Check the local services."
        # No vault operations should have been called
        assert mock_client.candidates.call_count == 0
        assert mock_client.suggest.call_count == 0
        assert mock_client.read.call_count == 0
        # No completions
        assert mock_model.complete.call_count == 0
        # No key on either stream
        assert "test-key" not in captured.out
        assert "test-key" not in captured.err
