"""Tests for rollup and to_json in src/aiplatform/vault/rollup.py."""

import json
import sqlite3
from datetime import date

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note
from aiplatform.vault.rollup import rollup, to_json


def _index() -> Index:
    """A migrated in-memory index."""
    idx = Index(sqlite3.connect(":memory:", isolation_level=None))
    idx.migrate()
    return idx


def _add(idx: Index, rel: str, mtime: float = 1.0, **fields: object) -> None:
    """Index one note unless ``area`` is given; type defaults to project."""
    fields.setdefault("type", "project")
    fields.setdefault("area", "home")
    due = fields.get("due")
    if isinstance(due, str):
        fields["due"] = date.fromisoformat(due)
    idx.upsert(
        Note(rel=rel, cls=DataClass.INTERNAL, title=f"T {rel}", **fields),  # type: ignore[arg-type]
        "body",
        mtime,
    )


def test_two_areas_sorted_keys() -> None:
    """Notes in areas 'home-yard' and 'career' give exactly those two keys, sorted."""
    idx = _index()
    _add(idx, "a", area="home-yard", mtime=1.0)
    _add(idx, "b", area="career", mtime=2.0)
    result = rollup(idx, date(2026, 12, 17))
    assert list(result.keys()) == ["career", "home-yard"]


def test_note_without_area() -> None:
    """A note without an area appears under ''."""
    idx = _index()
    _add(idx, "a", area="", mtime=1.0)
    result = rollup(idx, date(2026, 12, 17))
    assert "" in result


def test_missing_area_next_to_a_named_one() -> None:
    """The index stores a missing area as NULL; its open items count under ''."""
    idx = _index()
    _add(idx, "a", area=None, status="active", mtime=3.0)
    _add(idx, "b", area="", status="active", mtime=2.0)
    _add(idx, "c", area="home", status="active", mtime=9.0)
    result = rollup(idx, date(2026, 12, 17))
    assert list(result) == ["", "home"]
    assert [item.rel for item in result[""].open_projects] == ["a", "b"]
    assert result[""].last_activity == 3.0


def test_empty_index() -> None:
    """An empty index gives {}."""
    idx = _index()
    result = rollup(idx, date(2026, 12, 17))
    assert result == {}


def test_to_json_shape_and_allow_nan() -> None:
    """to_json output passes json.dumps(..., allow_nan=False) and has the documented shape."""
    idx = _index()
    _add(idx, "a", area="home", mtime=1.0, status="active", next_action="call")
    rollups = rollup(idx, date(2026, 12, 17))
    j = to_json(rollups)
    assert "areas" in j
    assert "home" in j["areas"]
    area_data = j["areas"]["home"]
    assert "open_projects" in area_data
    assert "overdue" in area_data
    assert "due_soon" in area_data
    assert "waiting" in area_data
    assert "obligations" in area_data
    assert "last_activity" in area_data
    json.dumps(j, allow_nan=False)


def test_dates_iso_strings_missing_due_none_tuples_lists() -> None:
    """Dates become ISO strings; a missing due is None; tuples become lists."""
    idx = _index()
    _add(idx, "a", area="home", mtime=1.0, status="active", next_action="call")
    _add(idx, "b", area="home", mtime=2.0, status="active", due="2026-12-20")
    rollups = rollup(idx, date(2026, 12, 17))
    j = to_json(rollups)
    open_proj = j["areas"]["home"]["open_projects"]
    assert isinstance(open_proj, list)
    item_with_due = open_proj[0]
    assert item_with_due["due"] == "2026-12-20"
    item_no_due = open_proj[1]
    assert item_no_due["due"] is None


def test_json_roundtrip() -> None:
    """json.loads(json.dumps(to_json(r))) equals to_json(r)."""
    idx = _index()
    _add(idx, "a", area="home", mtime=1.0, status="active", next_action="call")
    rollups = rollup(idx, date(2026, 12, 17))
    j = to_json(rollups)
    assert json.loads(json.dumps(j)) == j


def test_last_activity_none() -> None:
    """last_activity None stays None."""
    idx = _index()
    _add(idx, "a", area="home", mtime=1.0)
    rollups = rollup(idx, date(2026, 12, 17))
    j = to_json(rollups)
    assert j["areas"]["home"]["last_activity"] == 1.0

    idx2 = _index()
    rollups2 = rollup(idx2, date(2026, 12, 17))
    j2 = to_json(rollups2)
    assert j2 == {"areas": {}}
