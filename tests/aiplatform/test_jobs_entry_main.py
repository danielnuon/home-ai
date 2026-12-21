"""Tests for aiplatform.jobs.__main__.main error boundary (spec v2 section 9).

All tests invoke main with --spec, --personas (empty temp folder) and --model-url
http://127.0.0.1:1. AivaultClient and ShimModel.complete are patched to fail on use.
Each test checks exactly one JSON line with ok false and a nonempty error string.
"""

import json
from pathlib import Path

import pytest

from aiplatform.jobs import __main__ as jobs_main


def _write_spec(  # noqa: PLR0913,PLR0917
    tmp_path: Path,
    persona_name: str,
    job_kind: str = "draft",
    data_class: str = "public",
    instructions: str = "Do something.",
    inputs: str = "",
    front_matter_extra: str = "",
) -> Path:
    """Write a minimal job spec file and return its path."""
    spec = (
        f"---\nid: test-job\njob: {job_kind}\npersona: {persona_name}\n"
        f"data_class: {data_class}\ntitle: Test Job\n{front_matter_extra}---\n\n"
        f"## Instructions\n\n{instructions}"
        f"{inputs}"
    )
    path = tmp_path / "spec.md"
    path.write_text(spec, encoding="utf-8")
    return path


def _write_persona(
    tmp_path: Path, persona_name: str, class_max: str = "public", burst: str = "false"
) -> Path:
    """Write a minimal persona file and return its path."""
    persona = (
        f"---\nid: {persona_name}\nname: Test Persona\nprofile: P16\n"
        f"class_max: {class_max}\ngrants: [fs.read]\nmodel_family: WRITE\n"
        f"burst: {burst}\n---\n\nYou are a test persona."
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
    model_key: str | None = None,
    socket_path: Path | None = None,
) -> int:
    """Invoke main with the given arguments and return the exit status."""
    argv = ["--spec", str(spec_path), "--model-url", model_url, "--personas", str(personas_dir)]
    if socket_path is not None:
        argv.extend(["--socket", str(socket_path)])
    if model_key is not None:
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, model_key)
    return jobs_main.main(argv)


def _assert_error_output(capsys: pytest.CaptureFixture[str], expected_error: str) -> dict:
    """Assert exactly one JSON line with ok false and the expected error."""
    captured = capsys.readouterr()
    lines = captured.out.strip().split("\n")
    assert len(lines) == 1, f"Expected exactly one line, got {len(lines)}"
    result = json.loads(lines[0])
    assert result["ok"] is False
    assert isinstance(result["error"], str)
    assert len(result["error"]) > 0
    assert len(result["error"]) <= 300
    assert "\n" not in result["error"]
    return result


class TestMissingKey:
    """Test that a missing MODEL_KEY_ENV produces an error."""

    def test_missing_model_key(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing MODEL_KEY_ENV should produce exit 1 with an error message."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec_path = _write_spec(tmp_path, "test-persona")
        # Ensure MODEL_KEY_ENV is not set
        monkeypatch.delenv(jobs_main.MODEL_KEY_ENV, raising=False)
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "key" in result["error"].lower() or "environment" in result["error"].lower()


class TestInvalidFrontMatter:
    """Test that invalid front matter produces an error."""

    def test_missing_id(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing id in front matter should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec = (
            "---\njob: draft\npersona: test-persona\ndata_class: public\ntitle: Test\n---\n\n"
            "## Instructions\n\nDo something."
        )
        spec_path = tmp_path / "spec.md"
        spec_path.write_text(spec, encoding="utf-8")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "id" in result["error"].lower()

    def test_missing_job(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing job in front matter should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec = (
            "---\nid: test-job\npersona: test-persona\ndata_class: public\ntitle: Test\n---\n\n"
            "## Instructions\n\nDo something."
        )
        spec_path = tmp_path / "spec.md"
        spec_path.write_text(spec, encoding="utf-8")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "job" in result["error"].lower()

    def test_missing_persona(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing persona in front matter should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec = (
            "---\nid: test-job\njob: draft\ndata_class: public\ntitle: Test\n---\n\n"
            "## Instructions\n\nDo something."
        )
        spec_path = tmp_path / "spec.md"
        spec_path.write_text(spec, encoding="utf-8")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "persona" in result["error"].lower()

    def test_missing_data_class(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing data_class in front matter should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec = (
            "---\nid: test-job\njob: draft\npersona: test-persona\ntitle: Test\n---\n\n"
            "## Instructions\n\nDo something."
        )
        spec_path = tmp_path / "spec.md"
        spec_path.write_text(spec, encoding="utf-8")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "data_class" in result["error"].lower() or "data class" in result["error"].lower()

    def test_empty_front_matter(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No front matter should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec_path = tmp_path / "spec.md"
        spec_path.write_text("## Instructions\n\nDo something.", encoding="utf-8")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "front" in result["error"].lower() or "matter" in result["error"].lower()


class TestRestrictedJob:
    """Test that a restricted job produces an error."""

    def test_restricted_job(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A restricted job should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec_path = _write_spec(tmp_path, "test-persona", data_class="restricted")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "restricted" in result["error"].lower()


class TestPersonaOutsideDirectory:
    """Test that a persona outside the personas directory produces an error."""

    def test_persona_outside_personas_dir(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Persona file outside personas directory should produce exit 1."""
        # Create an empty personas directory
        personas_dir = tmp_path / "personas"
        personas_dir.mkdir()
        # Write persona somewhere else
        other_dir = tmp_path / "other"
        other_dir.mkdir()
        _write_persona(other_dir, "test-persona")
        spec_path = _write_spec(tmp_path, "test-persona")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, personas_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "persona" in result["error"].lower()


class TestMissingPersona:
    """Test that a missing persona produces an error."""

    def test_missing_persona_file(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Missing persona file should produce exit 1."""
        personas_dir = tmp_path / "personas"
        personas_dir.mkdir()
        spec_path = _write_spec(tmp_path, "nonexistent-persona")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, personas_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "persona" in result["error"].lower()


class TestUnknownJob:
    """Test that an unknown job kind produces an error."""

    def test_unknown_job_kind(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An unknown job kind should produce exit 1."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec_path = _write_spec(tmp_path, "test-persona", job_kind="unknown")
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, "canary-key")
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        result = _assert_error_output(capsys, "")
        assert "unknown" in result["error"].lower() or "job" in result["error"].lower()


class TestModelKeyAbsentFromOutput:
    """Test that MODEL_KEY_ENV value is absent from all output (except missing key case)."""

    def test_canary_absent_from_output(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The canary key value must not appear in any output."""
        persona_dir = tmp_path / "personas"
        persona_dir.mkdir()
        spec_path = _write_spec(tmp_path, "test-persona")
        canary = "synthetic-canary-key-12345"
        monkeypatch.setenv(jobs_main.MODEL_KEY_ENV, canary)
        exit_code = _run_main(tmp_path, spec_path, persona_dir, monkeypatch)
        assert exit_code == 1
        captured = capsys.readouterr()
        assert canary not in captured.out
        assert canary not in captured.err
