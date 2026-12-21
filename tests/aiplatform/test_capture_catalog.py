"""aivault (spec v2 7.1): first capture destinations do not depend on indexed notes."""

import json
from datetime import date
from pathlib import Path

import pytest

from aiplatform.aivault.service import AREAS, BRAIN_CLASSES, VaultService
from aiplatform.tool_server.identity import DataClass

BRAIN, TOOLS, OTHER = 466, 462, 0
TODAY = date(2026, 12, 18)


def _setup_vault(tmp_path: Path) -> VaultService:
    """Create a vault with empty directories for every class and subdir."""
    for cls in DataClass:
        for sub in ("areas", "projects", "notes", "drafts", "captures", "documents"):
            (Path(tmp_path) / cls.name.lower() / sub).mkdir(parents=True, exist_ok=True)
    (tmp_path / "_system").mkdir(exist_ok=True)
    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: TODAY)
    assert set(service.refresh()) == set(DataClass)
    return service


def _nonrestricted_areas() -> list[tuple[str, str, str]]:
    """Return the six non-restricted AREAS sorted by name (slug order)."""
    result = []
    for slug, (name, cls) in AREAS.items():
        if cls in BRAIN_CLASSES:
            result.append((slug, name, cls.name.lower()))
    result.sort(key=lambda t: t[0])
    return result


@pytest.fixture
def vault(tmp_path: Path) -> VaultService:
    """A vault with empty directories, no indexed notes."""
    return _setup_vault(tmp_path)


def test_destinations_include_all_nonrestricted_areas(vault: VaultService) -> None:
    """brain.areas returns destinations with all six non-restricted AREAs."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    assert answer["ok"]
    destinations = answer["destinations"]
    expected = _nonrestricted_areas()
    assert len(destinations) == len(expected)
    for dest, (slug, name, cls) in zip(destinations, expected, strict=False):
        assert dest["slug"] == slug
        assert dest["name"] == name
        assert dest["cls"] == cls


def test_destinations_have_exactly_slug_name_cls(vault: VaultService) -> None:
    """Each destination object has exactly slug, name and cls keys."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        assert set(dest.keys()) == {"slug", "name", "cls"}


def test_destinations_no_restricted_or_unknown(vault: VaultService) -> None:
    """No destination has a restricted or unknown class."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        assert dest["cls"] != "restricted"
        assert dest["cls"] in ("public", "internal")


def test_areas_is_empty(vault: VaultService) -> None:
    """The areas list is still empty after refresh."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    assert answer.get("areas", []) == []


def test_capture_succeeds_for_each_destination(vault: VaultService) -> None:
    """A real brain.capture succeeds for every advertised destination."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        capture = vault.handle(
            BRAIN,
            {
                "op": "brain.capture",
                "cls": dest["cls"],
                "area": dest["slug"],
                "title": f"Test {dest['slug']}",
                "text": "Body text.",
            },
        )
        assert capture["ok"], f"capture failed for {dest['slug']}: {capture}"


def test_mismatched_class_is_refused(vault: VaultService) -> None:
    """A mismatched class is refused even with data."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        wrong_cls = "internal" if dest["cls"] == "public" else "public"
        capture = vault.handle(
            BRAIN,
            {
                "op": "brain.capture",
                "cls": wrong_cls,
                "area": dest["slug"],
                "title": "Mismatched",
                "text": "Body.",
            },
        )
        assert not capture["ok"]
        assert capture["error"] == "refused"


def test_restricted_class_is_refused(vault: VaultService) -> None:
    """Restricted class is refused even with data."""
    capture = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "restricted",
            "area": "engineering",
            "title": "Restricted",
            "text": "Body.",
        },
    )
    assert not capture["ok"]
    assert capture["error"] == "step_up_required"


def test_unknown_class_is_refused(vault: VaultService) -> None:
    """Unknown class is refused."""
    capture = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "unknown",
            "area": "engineering",
            "title": "Unknown",
            "text": "Body.",
        },
    )
    assert not capture["ok"]
    assert capture["error"] == "bad_request"


def test_no_extra_destinations_after_refresh(vault: VaultService) -> None:
    """No extra destinations appear after a second refresh."""
    first = vault.handle(BRAIN, {"op": "brain.areas"})
    slug_set = {d["slug"] for d in first["destinations"]}
    # Do a capture to exercise the vault
    vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "public",
            "area": "engineering",
            "title": "Extra test",
            "text": "Body.",
        },
    )
    second = vault.handle(BRAIN, {"op": "brain.areas"})
    second_slug_set = {d["slug"] for d in second["destinations"]}
    assert slug_set == second_slug_set


def test_tools_caller_never_receives_catalog(vault: VaultService) -> None:
    """An unauthorized TOOLS caller never receives a catalog."""
    answer = vault.handle(TOOLS, {"op": "brain.areas"})
    assert not answer["ok"]
    assert answer["error"] == "forbidden"
    assert "destinations" not in answer


def test_destinations_order_is_name_order(vault: VaultService) -> None:
    """Destinations appear in name (slug) order."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    slugs = [d["slug"] for d in answer["destinations"]]
    assert slugs == sorted(slugs)


def test_destinations_are_stable_without_notes(vault: VaultService) -> None:
    """Destinations do not depend on indexed notes."""
    first = vault.handle(BRAIN, {"op": "brain.areas"})
    second = vault.handle(BRAIN, {"op": "brain.areas"})
    assert first["destinations"] == second["destinations"]


def test_destinations_json_serializable(vault: VaultService) -> None:
    """Destinations are JSON serializable."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    json.dumps(answer)
