"""Offline tests for MfluxEngine exception propagation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from aiplatform.inference.mflux_engine import MfluxEngine
from tests.aiplatform.test_mi1_image_invocation import _make_request


def test_exception_propagation() -> None:
    """Generate propagates an exact OSError from the injected render."""
    err = OSError("render failed")
    mock_render = Mock(side_effect=err)

    engine = MfluxEngine(mock_render)
    request = _make_request()
    out_path = Path("/tmp/out.png")

    with pytest.raises(OSError, match="render failed"):
        engine.generate(request, out_path)

    mock_render.assert_called_once_with(request, out_path)
