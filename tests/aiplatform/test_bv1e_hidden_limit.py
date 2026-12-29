"""Tests for brief_notes with hidden areas and BRIEF_MAX cap."""

import sqlite3
from unittest.mock import patch

from aiplatform.aivault.listings import brief_notes
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note


def _make_index() -> Index:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    index = Index(conn)
    index.migrate()
    return index


def _note(
    rel: str,
    title: str,
    type: str = "note",
    area: str | None = None,
    status: str | None = None,
    due: str | None = None,
    updated: str | None = None,
) -> Note:
    return Note(
        rel=rel,
        cls=DataClass.PUBLIC,
        type=type,
        title=title,
        area=area,
        status=status,
        due=None if due is None else __import__("datetime").date.fromisoformat(due),
        updated=None if updated is None else __import__("datetime").datetime.fromisoformat(updated),
    )


class TestBriefNotesHiddenLimit:
    """brief_notes with hidden areas and BRIEF_MAX=2 cap."""

    def test_hidden_areas_closed_types_and_limit(self) -> None:
        """Hidden tasks, closed tasks, ineligible types, two allowed, one past cap."""
        index = _make_index()

        # Hidden areas: multiple values including one with quotes to prove
        # excluded areas are bound as data.
        hidden = ("private", 'secret "area"')

        # Lexically earliest hidden tasks (excluded by area filter).
        index.upsert(
            _note("a/hidden1", "Hidden 1", type="task", area="private"),
            "body",
            1.0,
        )
        index.upsert(
            _note("a/hidden2", "Hidden 2", type="task", area='secret "area"'),
            "body",
            2.0,
        )

        # Closed tasks (excluded by status filter).
        index.upsert(
            _note("b/closed", "Closed", type="task", status="done"),
            "body",
            3.0,
        )

        # Ineligible types (excluded by type filter).
        index.upsert(
            _note("c/asset", "Asset", type="asset"),
            "body",
            4.0,
        )

        # Two allowed tasks (should appear in result, sorted by rel).
        index.upsert(_note("a/aaa", "AAA", type="task"), "body", 5.0)
        index.upsert(_note("a/bbb", "BBB", type="task"), "body", 6.0)

        # One allowed past the cap (excluded by LIMIT).
        index.upsert(_note("tasks/ccc", "CCC", type="task"), "body", 7.0)

        # Plain note in notes/leads/ (eligible by type=note + rel prefix
        # but past the cap).
        index.upsert(
            _note("notes/leads/lead1", "Lead", type="note"),
            "body",
            8.0,
        )

        # Task without an area (eligible but past cap).
        index.upsert(_note("tasks/ddd", "DDD", type="task"), "body", 9.0)

        with patch("aiplatform.aivault.listings.BRIEF_MAX", 2):
            result = brief_notes(index.conn, hidden)

        # Exactly two eligible rels returned.
        assert len(result) == 2

        # In order by rel.
        assert result[0]["rel"] == "a/aaa"
        assert result[1]["rel"] == "a/bbb"

        # Exact keys only.
        expected_keys = {"rel", "type", "title", "area", "status", "due", "updated"}
        for item in result:
            assert set(item.keys()) == expected_keys

        # No body marker in any row.
        for item in result:
            assert "body" not in item

        # No extra hidden row from hidden areas.
        for item in result:
            assert item["rel"] not in ("a/hidden1", "a/hidden2")

        # Hidden areas are bound as data: the quoted area excludes its note.
        for item in result:
            assert item["area"] != 'secret "area"'

        # Tasks without area come back with empty string area.
        assert result[0]["area"] == ""
        assert result[1]["area"] == ""
