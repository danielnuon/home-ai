"""Tests for the render process fixes (rfg5)."""

import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from aiplatform.inference.image_jobs import ImageRequest
from aiplatform.inference.mflux_render import (
    RenderFailed,
    mflux_render,
)

# Minimal valid PNG (1x1 pixel)
BODY = (
    b"\x89PNG\r\n\x1a\n"
    b"\x0d\x0a\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\r\n-\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture(autouse=True)
def _start_with_python(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the fake script through Python; the sandbox's /tmp is not executable."""
    real = subprocess.Popen

    def launch(argv: list[str], **options: Any) -> Any:
        return real([sys.executable, *argv], **options)

    monkeypatch.setattr(subprocess, "Popen", launch)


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


def _write_png(tmp_path: Path, path: Path) -> None:
    """Write a minimal valid PNG to *path*."""
    path.write_bytes(BODY)


def _make_fake_script(
    tmp_path: Path,
    script_body: str,
) -> Path:
    """Create a fake mflux-generate script in tmp_path."""
    script = tmp_path / "mflux-generate"
    script.write_text(script_body)
    script.chmod(0o755)
    return script


class TestArgvStartsWithModel:
    """Test that the script's argv[1:] starts with '--model'."""

    def test_argv_structure(self, tmp_path: Path) -> None:
        """The script's sys.argv[1:] starts with '--model'."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import json, sys, os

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

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(seed=42)
        render_fn(request, out_path)

        with open(tmp_path / "argv.json") as f:
            argv = json.load(f)

        # argv[1:] should start with "--model"
        assert argv[1].startswith("--model")


class TestStderrPipe:
    """Test that stderr is handled correctly (not a pipe nobody reads)."""

    def test_stderr_does_not_block(self, tmp_path: Path) -> None:
        """A script that writes 200,000 chars to stderr then a PNG succeeds."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os

                # Write 200,000 characters to stderr
                sys.stderr.write("x" * 200_000)
                sys.stderr.flush()

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        with patch("aiplatform.inference.mflux_render.TIMEOUT_S", 10):
            render_fn = mflux_render(script, model_dir, lambda: 99)
            request = _make_request(seed=42)
            render_fn(request, out_path)

        assert out_path.is_file()
        assert out_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


class TestFailureCases:
    """Test that various failure modes raise RenderFailed."""

    def test_non_zero_exit(self, tmp_path: Path) -> None:
        """A script that writes the output and exits 3 raises RenderFailed."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                sys.exit(3)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(seed=42)
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        assert not out_path.exists()

    def test_timeout(self, tmp_path: Path) -> None:
        """A script that writes the output and sleeps for 100s raises RenderFailed."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os, time

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                time.sleep(100)
                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        with patch("aiplatform.inference.mflux_render.TIMEOUT_S", 1):
            render_fn = mflux_render(script, model_dir, lambda: 99)
            request = _make_request(seed=42)
            with pytest.raises(RenderFailed):
                render_fn(request, out_path)

        assert not out_path.exists()

    def test_text_instead_of_png(self, tmp_path: Path) -> None:
        """A script that writes text instead of PNG raises RenderFailed."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                """\
                import sys, os

                # Write the output body as text
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "w") as f:
                        f.write("not a png")

                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(seed=42)
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        assert not out_path.exists()


class TestSymlinkOutput:
    """Test that symlinks at out_path are rejected."""

    def test_symlink_to_real_png(self, tmp_path: Path) -> None:
        """A script that makes the output a link to a real PNG raises RenderFailed."""
        # Create a real PNG file that the script will link to
        real_png = tmp_path / "real.png"
        _write_png(tmp_path, real_png)

        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os

                # Make the output a symlink to the real PNG
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    # Remove any existing out_path
                    if out_path.exists():
                        out_path.unlink()
                    os.symlink("{real_png}", out_path)

                sys.exit(0)
                """,
            ).replace("{real_png}", str(real_png)),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(seed=42)
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        # The linked file is still there and the link is gone
        assert real_png.exists()
        assert not out_path.exists()

    def test_dangling_link(self, tmp_path: Path) -> None:
        """A dangling link at out_path before the start raises RenderFailed."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        # Create a dangling symlink at out_path
        out_path.symlink_to(tmp_path / "nonexistent_target")

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(seed=42)
        with pytest.raises(RenderFailed):
            render_fn(request, out_path)

        # The script never ran (no output file created)
        assert not out_path.exists()


class TestPromptEncoding:
    """Test that the prompt is written and read as UTF-8."""

    def test_unicode_prompt(self, tmp_path: Path) -> None:
        r"""The prompt 'caf\u00e9 \u732b' reaches the script exactly."""
        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""\
                import sys, os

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

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        render_fn = mflux_render(script, model_dir, lambda: 99)
        request = _make_request(prompt="caf\u00e9 \u732b")
        render_fn(request, out_path)

        with open(tmp_path / "prompt.txt") as f:
            assert f.read() == "caf\u00e9 \u732b"


class TestKeyboardInterrupt:
    """Test that KeyboardInterrupt kills the process group and re-raises."""

    def test_keyboard_interrupt_kills_process_group(self, tmp_path: Path) -> None:
        """KeyboardInterrupt during wait kills the process group and re-raises."""
        import signal
        from unittest.mock import MagicMock

        script = _make_fake_script(
            tmp_path,
            textwrap.dedent(
                f"""                import sys, os, time

                # Write the output body
                out_idx = None
                for i, arg in enumerate(sys.argv):
                    if arg == "--output" and i + 1 < len(sys.argv):
                        out_idx = i + 1
                        break

                if out_idx is not None:
                    out_path = sys.argv[out_idx]
                    with open(out_path, "wb") as f:
                        f.write({BODY!r})

                time.sleep(100)
                sys.exit(0)
                """,
            ),
        )
        model_dir = tmp_path / "models"
        model_dir.mkdir()
        out_path = tmp_path / "out.png"

        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.returncode = None
        mock_proc.wait.side_effect = [KeyboardInterrupt("user interrupt"), None]

        with (
            patch("aiplatform.inference.mflux_render.subprocess.Popen", return_value=mock_proc),
            patch("aiplatform.inference.mflux_render.os.getpgid", return_value=12345),
            patch("aiplatform.inference.mflux_render.os.killpg") as mock_killpg,
        ):
            render_fn = mflux_render(script, model_dir, lambda: 99)
            request = _make_request(seed=42)
            with pytest.raises(KeyboardInterrupt):
                render_fn(request, out_path)

        mock_killpg.assert_called_once_with(12345, signal.SIGKILL)
        assert mock_proc.wait.call_count == 2
        assert not out_path.exists()
