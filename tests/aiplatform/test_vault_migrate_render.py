"""Tests for render in aiplatform.vault.migrate."""

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.migrate import MigrationError, render
from aiplatform.vault.notes import parse_note


def test_case_basic() -> None:
    """A case row gives the expected rel, front matter and body."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "waiting_on_third_party",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    rel, text = render("cases", case, asset_slugs={})
    assert rel == "notes/cases/fix-roof-c1.md"
    lines = text.split("\n")
    assert lines[0] == "---"
    assert lines[1] == "type: task"
    assert lines[2] == "area: home-yard"
    assert lines[3] == "status: waiting"
    assert lines[4] == "due: 2026-12-20"
    assert lines[5] == "next_action: Call roofer"
    assert lines[6] == "updated: 2026-12-17T10:00"
    assert lines[7] == "---"
    assert lines[8] == ""
    assert lines[9] == "# Fix roof"
    assert lines[10] == ""
    assert lines[11] == "Call roofer"
    assert lines[12] == ""
    assert lines[13] == "- status: waiting_on_third_party"
    assert lines[14] == "- due: 2026-12-20T00:00"
    assert lines[15] == "- updated: 2026-12-17T10:00:00"
    assert lines[16] == ""
    assert lines[17] == "Migrated from personal.db cases c1."


def test_case_status_mapping() -> None:
    """Every case status maps via STATUS_FOR_CASE."""
    for src, expected in [
        ("open", "active"),
        ("waiting_on_owner", "active"),
        ("waiting_on_third_party", "waiting"),
        ("scheduled", "waiting"),
        ("done", "done"),
        ("cancelled", "dropped"),
    ]:
        case = {
            "id": "c1",
            "domain": "home",
            "title": "Fix roof",
            "status": src,
            "due": "2026-12-20T00:00",
            "next_action": "Call roofer",
            "updated": "2026-12-17T10:00:00",
        }
        _, text = render("cases", case, asset_slugs={})
        assert f"status: {expected}" in text


def test_restricted_domain_raises() -> None:
    """A restricted domain raises MigrationError."""
    case = {
        "id": "c1",
        "domain": "finance",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    with pytest.raises(MigrationError):
        render("cases", case, asset_slugs={})


def test_unknown_domain_raises() -> None:
    """An unknown domain raises MigrationError."""
    case = {
        "id": "c1",
        "domain": "nope",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    with pytest.raises(MigrationError):
        render("cases", case, asset_slugs={})


def test_obligation_with_asset() -> None:
    """An obligation with a known asset_id includes asset and repeat/lead_days."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "rule": "monthly",
        "lead_days": 7,
        "next_due": "2026-12-25T00:00",
        "asset_id": "a1",
    }
    _, text = render("obligations", ob, asset_slugs={"a1": "honda-crv-a1"})
    assert "asset: honda-crv-a1" in text
    assert "repeat: monthly" in text
    assert "lead_days: 7" in text


def test_obligation_unknown_asset() -> None:
    """An obligation with an unknown asset_id leaves asset out."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "rule": "monthly",
        "lead_days": 7,
        "next_due": "2026-12-25T00:00",
        "asset_id": "unknown",
    }
    _, text = render("obligations", ob, asset_slugs={"a1": "honda-crv-a1"})
    assert "asset:" not in text


def test_asset_body() -> None:
    """An asset's body lists details_json keys sorted, then warranty_end and odometer."""
    asset = {
        "id": "a1",
        "domain": "home",
        "name": "Honda CRV",
        "details_json": {"color": "red", "year": "2020"},
        "warranty_end": "2027-01-01",
        "odometer": 50000,
    }
    _, text = render("assets", asset, asset_slugs={})
    assert "- color: red" in text
    assert "- year: 2020" in text
    assert "- warranty_end: 2027-01-01" in text
    assert "- odometer: 50000" in text


def test_project_status_paused() -> None:
    """Project status 'paused' becomes someday."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "paused",
        "due": "2027-06-01T00:00",
    }
    _, text = render("projects", proj, asset_slugs={})
    assert "status: someday" in text


def test_project_status_weird() -> None:
    """Project status 'weird' becomes active (default)."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "weird",
        "due": "2027-06-01T00:00",
    }
    _, text = render("projects", proj, asset_slugs={})
    assert "status: active" in text


def test_lead_status_won() -> None:
    """Lead status 'won' gives done."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "won",
        "notes": "Signed contract",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: done" in text


def test_lead_status_new() -> None:
    """Lead status 'new' gives active."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "new",
        "notes": "Initial contact",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: active" in text


def test_round_trip_case() -> None:
    """A case row round-trips through parse_note."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "waiting_on_third_party",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "task"
    assert note.area == "home-yard"
    assert note.status == "waiting"
    assert str(note.due) == "2026-12-20"
    assert note.title == "Fix roof"


def test_round_trip_obligation() -> None:
    """An obligation row round-trips through parse_note."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "rule": "monthly",
        "lead_days": 7,
        "next_due": "2026-12-25T00:00",
        "asset_id": "a1",
    }
    rel, text = render("obligations", ob, asset_slugs={"a1": "honda-crv-a1"})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "obligation"
    assert note.area == "home-yard"
    assert str(note.due) == "2026-12-25"
    assert note.title == "Service car"
    assert note.repeat == "monthly"
    assert note.lead_days == 7
    assert note.asset == "honda-crv-a1"


def test_round_trip_asset() -> None:
    """An asset row round-trips through parse_note."""
    asset = {
        "id": "a1",
        "domain": "home",
        "name": "Honda CRV",
        "details_json": {"color": "red", "year": "2020"},
        "warranty_end": "2027-01-01",
        "odometer": 50000,
    }
    rel, text = render("assets", asset, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "asset"
    assert note.area == "home-yard"
    assert note.title == "Honda CRV"


def test_round_trip_project() -> None:
    """A project row round-trips through parse_note."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "paused",
        "due": "2027-06-01T00:00",
    }
    rel, text = render("projects", proj, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "project"
    assert note.area == "career"
    assert note.status == "someday"
    assert str(note.due) == "2027-06-01"
    assert note.title == "Learn Rust"


def test_round_trip_lead() -> None:
    """A lead row round-trips through parse_note."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "won",
        "notes": "Signed contract",
    }
    rel, text = render("leads", lead, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.type == "note"
    assert note.area == "career"
    assert note.status == "done"
    assert note.title == "Client X"


def test_title_with_colon_and_bracket() -> None:
    """A title with ': ' and a leading '[' survives the round trip."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "[WIP]: Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.title == "[WIP]: Fix roof"
