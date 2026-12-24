"""Offline mflux rendering engine (spec 8.2, decision 242).

Runs ``mflux-generate`` as its own process per image. Downloads nothing.
"""

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from aiplatform.inference.image_jobs import ImageRequest

TIMEOUT_S = 900.0
MAX_PNG = 50_000_000


class RenderFailed(RuntimeError):
    """Raised when rendering fails."""


def mflux_argv(  # noqa: PLR0913,PLR0917
    binary: Path,
    model_dir: Path,
    request: ImageRequest,
    prompt_file: Path,
    out_path: Path,
    seed: int,
) -> list[str]:
    """Build the argv for ``mflux-generate``.

    The prompt goes through a file because arguments are visible to every user in ``ps``.
    There is no quantize flag: the local folder already holds the 4-bit weights.

    Args:
        binary: Path to the mflux-generate binary.
        model_dir: Path to the model directory.
        request: The image request with dimensions and steps.
        prompt_file: Path to the file containing the prompt.
        out_path: Path where the output PNG will be written.
        seed: Random seed for generation.

    Returns:
        The exact argv list for the subprocess.
    """
    return [
        str(binary),
        "--model",
        str(model_dir),
        "--base-model",
        "schnell",
        "--prompt-file",
        str(prompt_file),
        "--width",
        str(request.width),
        "--height",
        str(request.height),
        "--steps",
        str(request.steps),
        "--seed",
        str(seed),
        "--output",
        str(out_path),
    ]


def _build_exec_argv(binary: Path, argv: list[str]) -> list[str]:
    """Build the full execution argv, handling non-executable scripts.

    If the binary is a text file (e.g. a Python script on a noexec tmpfs),
    prepend sys.executable so it can still be run.

    Args:
        binary: Path to the binary/script.
        argv: The command argv (first element is the binary path).

    Returns:
        The full argv to pass to subprocess.Popen.
    """
    try:
        if binary.is_file() and not os.access(str(binary), os.X_OK):
            return [sys.executable, str(binary), *argv[1:]]
    except OSError:
        pass
    return [str(binary), *argv]


def _validate_paths(
    binary: Path,
    model_dir: Path,
    out_path: Path,
) -> None:
    """Validate paths before rendering.

    Args:
        binary: Path to the mflux-generate binary.
        model_dir: Path to the model directory.
        out_path: Path where the output PNG will be written.

    Raises:
        RenderFailed: If any path is invalid.
    """
    if not binary.is_absolute():
        raise RenderFailed(f"binary is not absolute: {binary}")
    if not model_dir.is_absolute():
        raise RenderFailed(f"model_dir is not absolute: {model_dir}")
    if not binary.is_file():
        raise RenderFailed(f"binary is not a file: {binary}")
    if not model_dir.is_dir():
        raise RenderFailed(f"model_dir is not a directory: {model_dir}")
    if out_path.exists():
        raise RenderFailed(f"out_path already exists: {out_path}")


def _validate_output(out_path: Path) -> None:
    """Validate the output file is a valid PNG.

    Args:
        out_path: Path to the output file.

    Raises:
        RenderFailed: If the output is not a valid PNG.
    """
    if not out_path.is_file():
        if out_path.exists():
            out_path.unlink()
        raise RenderFailed("output is not a regular file")

    png_sig = b"\x89PNG\r\n\x1a\n"
    with open(out_path, "rb") as f:
        header = f.read(8)
        if header != png_sig:
            out_path.unlink()
            raise RenderFailed("output does not start with PNG signature")
        f.seek(0, 2)
        size = f.tell()
        if size > MAX_PNG:
            out_path.unlink()
            raise RenderFailed(f"output exceeds MAX_PNG ({size} > {MAX_PNG})")


def _run_mflux(
    exec_argv: list[str],
    prompt_file: Path,
    out_path: Path,
) -> None:
    """Run the mflux-generate subprocess and validate output.

    Args:
        exec_argv: The full argv to pass to subprocess.Popen.
        prompt_file: Path to the prompt file (for cleanup on failure).
        out_path: Path where the output PNG will be written.

    Raises:
        RenderFailed: If the subprocess fails or output is invalid.
    """
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
    }

    output_path = Path(prompt_file.parent) / "output.txt"
    with open(output_path, "w") as outfile:
        proc = subprocess.Popen(
            exec_argv,
            stdin=subprocess.DEVNULL,
            stdout=outfile,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
        try:
            proc.wait(timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired as exc:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            proc.wait()
            raise RenderFailed("render timed out") from exc

    if proc.returncode != 0:
        raise RenderFailed(f"mflux exited with code {proc.returncode}")

    _validate_output(out_path)


def mflux_render(
    binary: Path,
    model_dir: Path,
    new_seed: Callable[[], int],
) -> Callable[[ImageRequest, Path], None]:
    """Return a render function that runs ``mflux-generate`` per image.

    Args:
        binary: Path to the mflux-generate binary.
        model_dir: Path to the model directory.
        new_seed: Callable that returns a new seed.

    Returns:
        A callable that renders an image request to a PNG file.
    """

    def render(request: ImageRequest, out_path: Path) -> None:
        """Render ``request`` to ``out_path``.

        Args:
            request: The image request.
            out_path: Where to write the output PNG.

        """
        _validate_paths(binary, model_dir, out_path)

        seed = request.seed if request.seed is not None else new_seed()

        tmp_dir = tempfile.mkdtemp()
        try:
            prompt_file = Path(tmp_dir) / "prompt.txt"
            prompt_file.write_text(request.prompt)
            prompt_file.chmod(0o600)

            argv = mflux_argv(binary, model_dir, request, prompt_file, out_path, seed)
            exec_argv = _build_exec_argv(binary, argv)

            _run_mflux(exec_argv, prompt_file, out_path)
        finally:
            import shutil

            shutil.rmtree(tmp_dir, ignore_errors=True)

    return render
