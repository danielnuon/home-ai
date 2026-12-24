"""Offline tests for MfluxEngine image invocation."""

from __future__ import annotations

from pathlib import Path

import pytest

from aiplatform.inference.image_jobs import ImageEngine, ImageError, ImageRequest
from aiplatform.inference.mflux_engine import MfluxEngine


def _make_request(  # noqa: PLR0913,PLR0917
    prompt: str = "A cat",
    width: int = 512,
    height: int = 512,
    steps: int = 4,
    seed: int | None = None,
    workspace: str = "test",
    data_class: str = "public",
    requested_by: str = "user",
) -> ImageRequest:
    """Build a minimal ImageRequest for testing."""
    return ImageRequest(
        prompt=prompt,
        width=width,
        height=height,
        steps=steps,
        seed=seed,
        workspace=workspace,
        data_class=data_class,
        requested_by=requested_by,
    )


def test_canonical_512_with_seed() -> None:
    """A canonical 512 request with seed renders successfully."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(width=512, height=512, seed=42)
    engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 1
    assert captured[0][0] is request
    assert captured[0][1] == Path("/tmp/out.png")


def test_canonical_1024_without_seed() -> None:
    """A canonical 1024 request without seed renders successfully."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(width=1024, height=1024, seed=None)
    engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 1
    assert captured[0][0] is request


def test_unsupported_dimensions() -> None:
    """Unsupported dimensions raise ImageError before calling render."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(width=800, height=600)
    with pytest.raises(ImageError):
        engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 0


def test_too_many_steps() -> None:
    """Steps exceeding the maximum raise ImageError."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(steps=9)
    with pytest.raises(ImageError):
        engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 0


def test_restricted_class() -> None:
    """Restricted data class raises ImageError."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(data_class="restricted")
    with pytest.raises(ImageError):
        engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 0


def test_untrimmed_prompt() -> None:
    """A prompt with leading/trailing whitespace is rejected."""
    captured: list[tuple[ImageRequest, Path]] = []

    def render(req: ImageRequest, path: Path) -> None:
        captured.append((req, path))

    engine = MfluxEngine(render)
    request = _make_request(prompt="  A cat  ")
    with pytest.raises(ImageError):
        engine.generate(request, Path("/tmp/out.png"))
    assert len(captured) == 0


def test_exception_propagation() -> None:
    """Exceptions from the runner are propagated."""

    def render(req: ImageRequest, path: Path) -> None:
        raise RuntimeError("runner failed")

    engine = MfluxEngine(render)
    request = _make_request()
    with pytest.raises(RuntimeError, match="runner failed"):
        engine.generate(request, Path("/tmp/out.png"))


def test_conformance_to_image_engine() -> None:
    """MfluxEngine is assignable to ImageEngine protocol."""
    engine: ImageEngine = MfluxEngine(lambda r, p: None)
    assert engine is not None
