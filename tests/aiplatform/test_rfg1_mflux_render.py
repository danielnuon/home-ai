"""Tests for mflux_render module."""

import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from aiplatform.inference.image_jobs import ImageRequest
from aiplatform.inference.mflux_render import (
    MAX_PNG,
    TIMEOUT_S,
    RenderFailed,
    mflux_argv,
    mflux_render,
)


@pytest.fixture(autouse=True)
def _start_with_python(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the fake script through Python; the sandbox's /tmp is not executable."""
    real = subprocess.Popen

    def launch(argv: list[str], **options: Any) -> Any:
        return real([sys.executable, *argv], **options)

    monkeypatch.setattr(subprocess, "Popen", launch)


def _make_fake_mflux(tmp_path: Path, exit_code: int = 0, body: bytes | None = None) -> Path:
    """Create a fake mflux-generate script in tmp_path.

    Args:
        tmp_path: Temporary directory.
        exit_code: Exit code the script should return.
        body: The PNG body to write to the output file. If None, writes a minimal PNG.

    Returns:
        Path to the fake script.
    """
    script = tmp_path / "mflux-generate"
    if body is None:
        # Minimal valid PNG (1x1 pixel)
        body = (
            b"\x89PNG\r\n\x1a\n"
            b"\x0d\x0a\x1a\n"
            b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde"
            b"\x00\x00\x00\x0cIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
            b"\r\n-\xb4"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    script.write_text(
        textwrap.dedent(
            f"""\
        #!{sys.executable}
        import sys
        import os
        import json

        # Write argv to a file for inspection
        with open("{tmp_path}/argv.json", "w") as f:
            json.dump(sys.argv, f)

        # Write environment to a file for inspection
        env = {{k: v for k, v in os.environ.items() if k in (
            "PATH", "HOME", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE",
            "HF_HUB_DISABLE_TELEMETRY", "SECRET_TOKEN"
        )}}
        with open("{tmp_path}/env.json", "w") as f:
            json.dump(env, f)

        # Read the prompt file
        prompt_file = None
        for i, arg in enumerate(sys.argv):
            if arg == "--prompt-file" and i + 1 < len(sys.argv):
                prompt_file = sys.argv[i + 1]
                break

        if prompt_file:
            with open(prompt_file) as f:
                prompt = f.read()
            with open("{tmp_path}/prompt.txt", "w") as f:
                f.write(prompt)

            # Write the prompt file permissions for testing
            with open("{tmp_path}/mode.txt", "w") as f:
                f.write(oct(os.stat(prompt_file).st_mode & 0o777))

        # Write the output body
        out_idx = None
        for i, arg in enumerate(sys.argv):
            if arg == "--output" and i + 1 < len(sys.argv):
                out_idx = i + 1
                break

        if out_idx is not None:
            out_path = sys.argv[out_idx]
            with open(out_path, "wb") as f:
                f.write({body!r})

        sys.exit({exit_code})
        """
        )
    )
    script.chmod(0o755)
    return script


def _make_request(
    prompt: str = "a cat",
    width: int = 512,
    height: int = 512,
    steps: int = 4,
    seed: int | None = None,
) -> ImageRequest:
    return ImageRequest(
        prompt=prompt,
        width=width,
        height=height,
        steps=steps,
        seed=seed,
        workspace="test",
        data_class="public",
        requested_by="tester",
    )


class TestMfluxArgv:
    """Tests for mflux_argv."""

    def test_argv_structure(self, tmp_path: Path) -> None:
        """Test the argv structure is correct."""
        binary = tmp_path / "mflux-generate"
        model_dir = tmp_path / "models"
        request = _make_request()
        prompt_file = tmp_path / "prompt.txt"
        out_path = tmp_path / "out.png"

        result = mflux_argv(binary, model_dir, request, prompt_file, out_path, 42)

        assert result == [
            str(binary),
            "--model",
            str(model_dir),
            "--base-model",
            "schnell",
            "--prompt-file",
            str(prompt_file),
            "--width",
            "512",
            "--height",
            "512",
            "--steps",
            "4",
            "--seed",
            "42",
            "--output",
            str(out_path),
        ]

    def test_argv_no_prompt_in_argv(self, tmp_path: Path) -> None:
        """The argv must not contain the prompt text."""
        binary = tmp_path / "mflux-generate"
        model_dir = tmp_path / "models"
        request = _make_request(prompt="secret prompt text")
        prompt_file = tmp_path / "prompt.txt"
        out_path = tmp_path / "out.png"

        result = mflux_argv(binary, model_dir, request, prompt_file, out_path, 42)

        # Check that the prompt text does not appear in any argument
        prompt_text = "secret prompt text"
        for part in result:
            assert prompt_text not in part

    def test_argv_all_strings(self, tmp_path: Path) -> None:
        """All argv elements are strings."""
        binary = tmp_path / "mflux-generate"
        model_dir = tmp_path / "models"
        request = _make_request()
        prompt_file = tmp_path / "prompt.txt"
        out_path = tmp_path / "out.png"

        result = mflux_argv(binary, model_dir, request, prompt_file, out_path, 42)

        assert all(isinstance(x, str) for x in result)


class TestMfluxRender:
    """Tests for mflux_render."""

    def test_successful_render(self, tmp_path: Path) -> None:
        """A successful render produces a valid PNG."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(seed=42)
        render_fn(request, out_path)

        assert out_path.is_file()
        with open(out_path, "rb") as f:
            assert f.read(8) == b"\x89PNG\r\n\x1a\n"

    def test_argv_is_exact(self, tmp_path: Path) -> None:
        """The argv passed to the script is exact."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(seed=42)
        render_fn(request, out_path)

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)

        # The script receives the mflux_argv values (argv[1:] if sys.executable was prepended)
        binary_str = str(fake)
        mflux_argv = argv

        # The prompt file path is in a temp directory, not tmp_path
        # Extract the prompt file path from the argv
        prompt_file_idx = mflux_argv.index("--prompt-file")
        prompt_file_path = mflux_argv[prompt_file_idx + 1]

        assert mflux_argv == [
            binary_str,
            "--model",
            str(model_dir),
            "--base-model",
            "schnell",
            "--prompt-file",
            prompt_file_path,
            "--width",
            "512",
            "--height",
            "512",
            "--steps",
            "4",
            "--seed",
            "42",
            "--output",
            str(out_path),
        ]

    def test_script_saw_prompt_file_text(self, tmp_path: Path) -> None:
        """The script saw the prompt file's exact text."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(prompt="hello world")
        render_fn(request, out_path)

        with open(tmp_path / "prompt.txt") as f:
            assert f.read() == "hello world"

    def test_environment_has_offline_vars(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The environment has the offline variables."""
        monkeypatch.setenv("SECRET_TOKEN", "x")
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(seed=42)
        render_fn(request, out_path)

        with open(tmp_path / "env.json") as f:
            env = json.load(f)

        assert env.get("HF_HUB_OFFLINE") == "1"
        assert env.get("TRANSFORMERS_OFFLINE") == "1"
        assert env.get("HF_HUB_DISABLE_TELEMETRY") == "1"
        assert "SECRET_TOKEN" not in env

    def test_seed_used(self, tmp_path: Path) -> None:
        """A given seed is used."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(seed=123)
        render_fn(request, out_path)

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)

        mflux_argv = argv

        assert "--seed" in mflux_argv
        idx = mflux_argv.index("--seed")
        assert mflux_argv[idx + 1] == "123"

    def test_none_uses_new_seed(self, tmp_path: Path) -> None:
        """None uses new_seed."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 777)
        request = _make_request(seed=None)
        render_fn(request, out_path)

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)

        mflux_argv = argv

        assert "--seed" in mflux_argv
        idx = mflux_argv.index("--seed")
        assert mflux_argv[idx + 1] == "777"

    def test_exit_3_message_has_code_not_prompt(self, tmp_path: Path) -> None:
        """Exit 3 with the prompt on stderr: the message has 3 and not the prompt."""
        fake = _make_fake_mflux(tmp_path, exit_code=3)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(prompt="my secret prompt")
        with pytest.raises(RenderFailed) as exc_info:
            render_fn(request, out_path)

        msg = str(exc_info.value)
        assert "3" in msg
        assert "my secret prompt" not in msg

    def test_hang_killed_on_timeout(self, tmp_path: Path) -> None:
        """A hang with a short timeout (monkeypatch) is killed."""
        # Create a script that hangs
        script = tmp_path / "mflux-generate"
        script.write_text(
            textwrap.dedent(
                f"""\
            #!{sys.executable}
            import time
            time.sleep(100)
            """
            )
        )
        script.chmod(0o755)

        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request()

        with patch("aiplatform.inference.mflux_render.TIMEOUT_S", 0.1):
            with pytest.raises(RenderFailed) as exc_info:
                render_fn(request, out_path)

            assert "timed out" in str(exc_info.value).lower()

    def test_text_png_refused_and_removed(self, tmp_path: Path) -> None:
        """Text instead of a PNG is refused and removed."""
        fake = _make_fake_mflux(tmp_path, body=b"not a png at all")
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        assert not out_path.exists()

    def test_relative_binary_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Relative binary path is refused."""
        monkeypatch.chdir(tmp_path)
        fake = Path("mflux-generate")
        fake.write_text("#!/bin/bash\necho hi")
        fake.chmod(0o755)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed, match="not absolute"):
            render_fn(request, out_path)

    def test_relative_model_dir_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Relative model_dir is refused."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = Path("models")
        monkeypatch.chdir(tmp_path)
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed, match="not absolute"):
            render_fn(request, out_path)

    def test_missing_model_folder_refused(self, tmp_path: Path) -> None:
        """A missing model folder is refused before anything runs."""
        fake = tmp_path / "mflux-generate"
        fake.write_text("#!/bin/bash\necho hi")
        fake.chmod(0o755)
        model_dir = tmp_path / "nonexistent_models"
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

    def test_existing_output_refused(self, tmp_path: Path) -> None:
        """An existing output is refused before anything runs."""
        fake = tmp_path / "mflux-generate"
        fake.write_text("#!/bin/bash\necho hi")
        fake.chmod(0o755)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"
        out_path.write_text("existing")

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

    def test_no_temp_folder_left_after_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No temporary folder is left after success."""
        scratch = tmp_path / "scratch"
        scratch.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(scratch))
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request(seed=42)
        render_fn(request, out_path)

        assert list(scratch.iterdir()) == []

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)
        prompt_file_idx = argv.index("--prompt-file")
        assert argv[prompt_file_idx + 1].startswith(str(scratch))

    def test_no_temp_folder_left_after_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No temporary folder is left after failure."""
        scratch = tmp_path / "scratch"
        scratch.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(scratch))
        fake = _make_fake_mflux(tmp_path, body=b"not png")
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        assert list(scratch.iterdir()) == []

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)
        prompt_file_idx = argv.index("--prompt-file")
        assert argv[prompt_file_idx + 1].startswith(str(scratch))

    def test_prompt_file_permissions(self, tmp_path: Path) -> None:
        """The prompt file has mode 0o600."""
        fake = _make_fake_mflux(tmp_path)
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        render_fn(request, out_path)

        with open(tmp_path / "mode.txt") as f:
            assert f.read() == "0o600"

    def test_binary_not_file_refused(self, tmp_path: Path) -> None:
        """A binary that is not a file is refused."""
        fake = tmp_path / "not_a_binary"
        fake.mkdir()
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(fake, model_dir, lambda: 99)
        request = _make_request()
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

    def test_constants(self) -> None:
        """Constants have correct values."""
        assert TIMEOUT_S == 900.0
        assert MAX_PNG == 50_000_000
        assert issubclass(RenderFailed, RuntimeError)
