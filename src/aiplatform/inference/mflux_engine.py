"""Mflux engine adapter: FLUX.1-schnell image generation via the local runner.

The ``MfluxEngine`` class implements the ``ImageEngine`` protocol from
``image_jobs.py``. It delegates to an injected runner (a ``Callable`` that receives
``argv`` and a timeout, returning ``(exit_code, output)``) so tests can use a fake
without any model weights. Size and step validation happens before the runner is
called; a missing weights folder raises ``RuntimeError``.

This file is a protected path (spec v2 9.3.3).
"""

from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

from aiplatform.inference.image_jobs import ImageEngine, ImageRequest

FLUX_SIDES = frozenset({512, 768, 1024})
"""Allowed width and height in pixels (FLUX works in multiples of 64)."""

FLUX_STEPS_MIN = 1
FLUX_STEPS_MAX = 8
"""FLUX.1-schnell is distilled for about 4 steps; more only costs time."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class MfluxEngine(ImageEngine):
    """Image engine backed by the mflux CLI runner (FLUX.1-schnell at 4-bit).

    Args:
        runner: A callable that takes ``(argv: list[str], timeout: int)`` and returns
            ``(exit_code: int, output: str)``. Tests inject a fake; the real runner
            invokes the mflux binary.
        weights_dir: Path to the directory containing the FLUX model weights.

    Raises:
        RuntimeError: ``weights_dir`` does not exist when the engine is instantiated.
    """

    def __init__(
        self, runner: Callable[[list[str], int], tuple[int, str]], weights_dir: Path
    ) -> None:
        """Create the engine, validating the weights directory.

        Args:
            runner: The injected runner callable.
            weights_dir: Path to the model weights directory.

        Raises:
            RuntimeError: When ``weights_dir`` does not exist.
        """
        _ = (runner, weights_dir)
        _not_written("mflux-engine")

    def generate(self, request: ImageRequest, out_path: Path) -> None:
        """Render ``request`` to a PNG at ``out_path`` via the runner.

        Validates size and steps before calling the runner. Raises ``ValueError``
        for out-of-range size or steps; raises ``RuntimeError`` on runner failure.

        Args:
            request: The image request from ``parse_request``.
            out_path: Where the PNG file is written.

        Raises:
            ValueError: ``request.width`` or ``request.height`` not in ``FLUX_SIDES``,
                or ``request.steps`` outside ``FLUX_STEPS_MIN`` to ``FLUX_STEPS_MAX``.
            RuntimeError: The runner returns a non-zero exit code.
        """
        _ = (request, out_path)
        _not_written("mflux-engine")
