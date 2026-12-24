"""MFLUX image engine that wraps a local runner via injection."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from aiplatform.inference.image_jobs import ImageError, ImageRequest, parse_request


class MfluxEngine:
    """Wraps an injected render callable to produce images from requests.

    Args:
        render: A callable that accepts a checked ImageRequest and an output Path.

    Raises:
        ImageError: If the request is not canonical (fails re-parsing).
    """

    def __init__(self, render: Callable[[ImageRequest, Path], None]) -> None:
        """Initialize with the injected render function.

        Args:
            render: The local mflux runner callable.
        """
        self.render = render

    def generate(self, request: ImageRequest, out_path: Path) -> None:
        """Render *request* to *out_path* via the injected runner.

        Re-checks the request through ``parse_request`` to ensure it is
        canonical, then forwards it once to the injected render function.

        Args:
            request: The image request to render.
            out_path: Destination path for the output image.

        Raises:
            ImageError: If the request is not canonical.
            RuntimeError: If the runner raises an exception (propagated).
        """
        # Rebuild the dict that parse_request expects
        d: dict[str, Any] = asdict(request)
        d.pop("requested_by", None)
        if d.get("seed") is None:
            d.pop("seed", None)
        # Re-parse to verify canonical form; this will raise ImageError
        # if anything is wrong.
        checked = parse_request(d, request.requested_by)
        if checked != request:
            raise ImageError("request is not canonical")
        self.render(request, out_path)
