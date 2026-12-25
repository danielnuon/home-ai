"""aivault (spec v2 7.1): first capture destinations do not depend on indexed notes."""

import json
from datetime import date
from pathlib import Path

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS

BRAIN, TOOLS, OTHER = 466, 462, 0
TODAY = date(2026, 12, 18)


def _setup_vault(tmp_path: Path) -> VaultService:
    """Create a vault with empty directories for every class and subdir."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (Path(tmp_path) / cls.name.lower() / sub).mkdir(parents=True, exist_ok=True)
    (tmp_path / "_system").mkdir(exist_ok=True)
    service = VaultService(tmp_path, BRAIN, TOOLS, today=lambda: TODAY)
    assert set(service.refresh()) == set(DataClass)
    return service


def _capture_areas() -> list[tuple[str, str, str]]:
    """Return the four capture-capable AREAs sorted by name."""
    return [
        ("career", "Career", "internal"),
        ("family-admin", "Family admin", "internal"),
        ("home-yard", "Home and yard", "internal"),
        ("vehicles", "Vehicles", "internal"),
    ]


@pytest.fixture
def vault(tmp_path: Path) -> VaultService:
    """A vault with empty directories, no indexed notes."""
    return _setup_vault(tmp_path)


def test_destinations_include_all_nonrestricted_areas(vault: VaultService) -> None:
    """brain.areas returns destinations with all four capture-capable AREAs."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    assert answer["ok"]
    destinations = answer["destinations"]
    expected = _capture_areas()
    assert len(destinations) == len(expected)
    for dest, (slug, name, cls) in zip(destinations, expected, strict=True):
        assert dest["slug"] == slug
        assert dest["name"] == name
        assert dest["cls"] == cls


def test_destinations_have_exactly_slug_name_cls(vault: VaultService) -> None:
    """Every destination has exactly slug, name and cls keys."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        assert set(dest.keys()) == {"slug", "name", "cls"}


def test_destinations_no_restricted_or_unknown(vault: VaultService) -> None:
    """No destination has a restricted or unknown class."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        assert dest["cls"] != "restricted"
        assert dest["cls"] in ("public", "internal")


def test_only_locked_areas_show_without_notes(vault: VaultService) -> None:
    """No open area has a card after refresh; the restricted ones are there, locked."""
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    assert {(a["cls"], a["locked"]) for a in answer["areas"]} == {("restricted", True)}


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
                "title": f"Test {dest['slug']}",
                "text": "Body text.",
            },
        )
        assert not capture["ok"]
        assert capture["error"] in ("bad_request", "refused")


def test_no_extra_destinations_after_refresh(vault: VaultService) -> None:
    """No extra destinations appear after a second refresh."""
    first = vault.handle(BRAIN, {"op": "brain.areas"})
    slug_set = {d["slug"] for d in first["destinations"]}
    # Do a capture to exercise the vault
    capture = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "internal",
            "area": "home-yard",
            "title": "Extra test",
            "text": "Body.",
        },
    )
    assert capture["ok"]
    assert slug_set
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


def test_public_capture_into_side_projects_is_refused(vault: VaultService) -> None:
    """A capture with class public into side-projects is refused.

    No destination has class public.
    """
    answer = vault.handle(BRAIN, {"op": "brain.areas"})
    for dest in answer["destinations"]:
        assert dest["cls"] != "public"
    capture = vault.handle(
        BRAIN,
        {
            "op": "brain.capture",
            "cls": "public",
            "area": "side-projects",
            "title": "Side project",
            "text": "Body.",
        },
    )
    assert not capture["ok"]
