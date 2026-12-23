"""Regression tests for absent optional fields when exporting nullable rows.

Verifies that render, split_front_matter and parse_note handle None/SQL NULL
values correctly: absent metadata keys, correct heading, no literal None
values, and round-trip with no due.
"""

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.migrate import render
from aiplatform.vault.notes import parse_note, split_front_matter


def _fm_keys(text: str) -> list[str]:
    """Return the front-matter keys from *text* in order."""
    fm, _body, _first = split_front_matter(text)
    return list(fm.keys())


# ---------------------------------------------------------------------------
# Cases: due, next_action, updated all None, status open
# ---------------------------------------------------------------------------


def test_case_null_due_next_action_updated_absent_keys() -> None:
    """A case with due, next_action, updated all None omits those keys."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": None,
        "next_action": None,
        "updated": None,
    }
    _rel, text = render("cases", case, asset_slugs={})
    keys = _fm_keys(text)
    assert "due" not in keys
    assert "next_action" not in keys
    assert "updated" not in keys


def test_case_null_due_next_action_updated_correct_heading() -> None:
    """The heading is the title even when all optional fields are None."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": None,
        "next_action": None,
        "updated": None,
    }
    _, text = render("cases", case, asset_slugs={})
    assert "# Fix roof" in text


def test_case_null_due_next_action_updated_no_literal_none() -> None:
    """No literal 'None' string appears in the rendered note."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": None,
        "next_action": None,
        "updated": None,
    }
    _, text = render("cases", case, asset_slugs={})
    assert "None" not in text


def test_case_null_due_next_action_updated_round_trip_no_due() -> None:
    """Round-trip through parse_note: no due, correct type and status."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": None,
        "next_action": None,
        "updated": None,
    }
    _rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=_rel, cls=DataClass.INTERNAL)
    assert note.type == "task"
    assert note.area == "home-yard"
    assert note.status == "active"
    assert note.due is None
    assert note.next_action is None
    assert note.updated is None
    assert note.title == "Fix roof"


# ---------------------------------------------------------------------------
# Obligations: next_due, rule, lead_days, asset_id all None
# ---------------------------------------------------------------------------


def test_obligation_null_fields_no_link() -> None:
    """Obligation with next_due, rule, lead_days, asset_id all None has no asset link."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "next_due": None,
        "rule": None,
        "lead_days": None,
        "asset_id": None,
    }
    _rel, text = render("obligations", ob, asset_slugs={"None": "honda-crv-a1"})
    assert "asset:" not in text
    assert "None" not in text


def test_obligation_null_fields_round_trip() -> None:
    """Round-trip an obligation with all optional fields None."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "next_due": None,
        "rule": None,
        "lead_days": None,
        "asset_id": None,
    }
    _rel, text = render("obligations", ob, asset_slugs={})
    note = parse_note(text, rel=_rel, cls=DataClass.INTERNAL)
    assert note.type == "obligation"
    assert note.area == "home-yard"
    assert note.title == "Service car"
    assert note.due is None
    assert note.repeat is None
    assert note.lead_days is None
    assert note.asset is None


# ---------------------------------------------------------------------------
# Projects: null due omitted
# ---------------------------------------------------------------------------


def test_project_null_due_omitted() -> None:
    """A project with a null due omits the due key from front matter."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "active",
        "due": None,
    }
    _rel, text = render("projects", proj, asset_slugs={})
    keys = _fm_keys(text)
    assert "due" not in keys


def test_project_null_due_round_trip() -> None:
    """Round-trip a project with null due."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "active",
        "due": None,
    }
    _rel, text = render("projects", proj, asset_slugs={})
    note = parse_note(text, rel=_rel, cls=DataClass.INTERNAL)
    assert note.type == "project"
    assert note.area == "career"
    assert note.status == "active"
    assert note.due is None
    assert note.title == "Learn Rust"


# ---------------------------------------------------------------------------
# Non-null due and 0 lead_days retained
# ---------------------------------------------------------------------------


def test_non_null_due_retained() -> None:
    """A non-null due is retained in front matter and round-trips."""
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": None,
        "updated": None,
    }
    _rel, text = render("cases", case, asset_slugs={})
    keys = _fm_keys(text)
    assert "due" in keys
    note = parse_note(text, rel=_rel, cls=DataClass.INTERNAL)
    assert str(note.due) == "2026-12-20"


def test_zero_lead_days_retained() -> None:
    """An obligation with lead_days=0 retains it in front matter and round-trips."""
    ob = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "next_due": "2026-12-25T00:00",
        "rule": "monthly",
        "lead_days": 0,
        "asset_id": None,
    }
    _rel, text = render("obligations", ob, asset_slugs={})
    keys = _fm_keys(text)
    assert "lead_days" in keys
    note = parse_note(text, rel=_rel, cls=DataClass.INTERNAL)
    assert note.lead_days == 0
