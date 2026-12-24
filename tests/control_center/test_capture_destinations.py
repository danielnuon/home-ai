"""Tests for CaptureDestination and AreasOverview destinations field."""

import pytest
from pydantic import ValidationError

from control_center.contract.vault import (
    AreasOverview,
    CaptureDestination,
)


def test_empty_areas_with_nonempty_destinations() -> None:
    """AreasOverview with empty areas list and a nonempty destinations list."""
    dest = CaptureDestination(slug="projects", name="Projects", cls="public")
    overview = AreasOverview(areas=[], problems=0, updated=None, destinations=[dest])
    assert overview.areas == []
    assert len(overview.destinations) == 1
    assert overview.destinations[0].slug == "projects"


def test_legacy_default_empty_destinations() -> None:
    """AreasOverview without destinations field defaults to empty list."""
    overview = AreasOverview(areas=[], problems=0, updated=None)
    assert overview.destinations == []


def test_independent_default_instances() -> None:
    """Two AreasOverview instances have independent destinations lists."""
    o1 = AreasOverview(areas=[], problems=0, updated=None)
    o2 = AreasOverview(areas=[], problems=0, updated=None)
    dest = CaptureDestination(slug="x", name="X", cls="public")
    o1.destinations.append(dest)
    assert len(o1.destinations) == 1
    assert len(o2.destinations) == 0


def test_capture_destination_roundtrip() -> None:
    """CaptureDestination serialises and deserialises correctly."""
    original = CaptureDestination(slug="notes", name="Notes", cls="internal")
    dumped = original.model_dump()
    restored = CaptureDestination(**dumped)
    assert restored.slug == "notes"
    assert restored.name == "Notes"
    assert restored.cls == "internal"


def test_areas_overview_roundtrip() -> None:
    """AreasOverview serialises and deserialises correctly."""
    dest = CaptureDestination(slug="work", name="Work", cls="public")
    original = AreasOverview(areas=[], problems=1, updated=None, destinations=[dest])
    dumped = original.model_dump()
    restored = AreasOverview(**dumped)
    assert len(restored.destinations) == 1
    assert restored.destinations[0].slug == "work"


def test_invalid_cls_rejected() -> None:
    """CaptureDestination rejects cls values outside public/internal."""
    with pytest.raises(ValidationError):
        CaptureDestination(slug="x", name="X", cls="restricted")


def test_restricted_cls_rejected() -> None:
    """CaptureDestination rejects restricted cls (CaptureClass does not include it)."""
    with pytest.raises(ValidationError):
        CaptureDestination(slug="x", name="X", cls="restricted")
