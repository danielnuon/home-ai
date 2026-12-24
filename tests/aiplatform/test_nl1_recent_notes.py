"""Tests for recent_notes in aiplatform.aivault.listings."""

import sqlite3

import pytest

from aiplatform.aivault.listings import LISTED_TITLE_MAX, RECENT_MAX, recent_notes
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.index import Index
from aiplatform.vault.notes import Note


def _make_index() -> Index:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    index = Index(conn)
    index.migrate()
    return index


def _note(rel: str, title: str, area: str | None = None) -> Note:
    return Note(
        rel=rel,
        cls=DataClass.PUBLIC,
        type="note",
        title=title,
        area=area,
    )


class TestRecentNotesBasic:
    """Basic functionality of recent_notes."""

    def test_empty_index_returns_empty_list(self) -> None:
        """An empty index gives []."""
        index = _make_index()
        result = recent_notes(index.conn, "drafts", [])
        assert result == []

    def test_newest_first(self) -> None:
        """Newest file time first, then rel."""
        index = _make_index()
        index.upsert(_note("captures/a.md", "A"), "body", 1.0)
        index.upsert(_note("captures/b.md", "B"), "body", 2.0)
        index.upsert(_note("captures/c.md", "C"), "body", 3.0)

        result = recent_notes(index.conn, "captures", [])
        assert len(result) == 3
        assert result[0]["rel"] == "captures/c.md"
        assert result[1]["rel"] == "captures/b.md"
        assert result[2]["rel"] == "captures/a.md"

    def test_same_time_sorted_by_rel(self) -> None:
        """Two notes with the same time are sorted by rel."""
        index = _make_index()
        index.upsert(_note("captures/b.md", "B"), "body", 1.0)
        index.upsert(_note("captures/a.md", "A"), "body", 1.0)
        index.upsert(_note("captures/c.md", "C"), "body", 1.0)

        result = recent_notes(index.conn, "captures", [])
        assert len(result) == 3
        assert result[0]["rel"] == "captures/a.md"
        assert result[1]["rel"] == "captures/b.md"
        assert result[2]["rel"] == "captures/c.md"


class TestRecentNotesFolderFiltering:
    """Folder matching: drafts should not match drafts-old or projects/drafts."""

    def test_drafts_does_not_match_drafts_old(self) -> None:
        """drafts-old/x.md is not in the answer for drafts."""
        index = _make_index()
        index.upsert(_note("drafts-old/x.md", "X"), "body", 10.0)
        index.upsert(_note("drafts/y.md", "Y"), "body", 5.0)

        result = recent_notes(index.conn, "drafts", [])
        assert len(result) == 1
        assert result[0]["rel"] == "drafts/y.md"

    def test_drafts_does_not_match_projects_drafts(self) -> None:
        """projects/drafts/x.md is not in the answer for drafts."""
        index = _make_index()
        index.upsert(_note("projects/drafts/x.md", "X"), "body", 10.0)
        index.upsert(_note("drafts/y.md", "Y"), "body", 5.0)

        result = recent_notes(index.conn, "drafts", [])
        assert len(result) == 1
        assert result[0]["rel"] == "drafts/y.md"

    def test_captures_does_not_match_other_folders(self) -> None:
        """captures/x.md is not in the answer for drafts."""
        index = _make_index()
        index.upsert(_note("captures/x.md", "X"), "body", 10.0)
        index.upsert(_note("drafts/y.md", "Y"), "body", 5.0)

        result = recent_notes(index.conn, "drafts", [])
        assert len(result) == 1
        assert result[0]["rel"] == "drafts/y.md"


class TestRecentNotesLimit:
    """RECENT_MAX limit: 31 notes give 30, oldest left out."""

    def test_limit_30_from_31_notes(self) -> None:
        """31 notes give 30, and the oldest is the one left out."""
        index = _make_index()
        for i in range(31):
            index.upsert(_note(f"captures/note{i}.md", f"Note {i}"), "body", float(i))

        result = recent_notes(index.conn, "captures", [])
        assert len(result) == RECENT_MAX
        # The oldest (mtime=0.0) should be left out
        assert result[-1]["rel"] == "captures/note1.md"
        assert result[0]["rel"] == "captures/note30.md"

    def test_limit_with_hidden_areas(self) -> None:
        """31 newer notes in area health and one older in home-yard.

        With ('health',) hidden: only the older one.
        """
        index = _make_index()
        for i in range(31):
            index.upsert(
                _note(f"captures/health/{i}.md", f"Health {i}", area="health"),
                "body",
                float(i + 1),
            )
        index.upsert(
            _note("captures/home-yard/old.md", "Old", area="home-yard"),
            "body",
            0.0,
        )

        result = recent_notes(index.conn, "captures", ("health",))
        assert len(result) == 1
        assert result[0]["rel"] == "captures/home-yard/old.md"


class TestRecentNotesHiddenAreas:
    """Hidden areas filtering."""

    def test_hidden_health_only_older_shown(self) -> None:
        """31 newer notes in area health and one older in home-yard.

        With ('health',) hidden: only the older one.
        """
        index = _make_index()
        for i in range(31):
            index.upsert(
                _note(f"captures/health/{i}.md", f"Health {i}", area="health"),
                "body",
                float(i + 1),
            )
        index.upsert(
            _note("captures/home-yard/old.md", "Old", area="home-yard"),
            "body",
            0.0,
        )

        result = recent_notes(index.conn, "captures", ("health",))
        assert len(result) == 1
        assert result[0]["rel"] == "captures/home-yard/old.md"

    def test_without_area_both_listed(self) -> None:
        """Without an area and with an unknown area: both listed."""
        index = _make_index()
        index.upsert(_note("captures/noarea.md", "No Area"), "body", 2.0)
        index.upsert(_note("captures/unknown.md", "Unknown", area="unknown"), "body", 1.0)

        result = recent_notes(index.conn, "captures", ("health",))
        assert len(result) == 2
        assert result[0]["rel"] == "captures/noarea.md"
        assert result[1]["rel"] == "captures/unknown.md"

    def test_nothing_hidden_all_kept_up_to_limit(self) -> None:
        """Nothing hidden: all kept up to the limit."""
        index = _make_index()
        for i in range(30):
            index.upsert(_note(f"captures/note{i}.md", f"Note {i}"), "body", float(i))

        result = recent_notes(index.conn, "captures", [])
        assert len(result) == 30
        assert result[0]["rel"] == "captures/note29.md"
        assert result[-1]["rel"] == "captures/note0.md"


class TestRecentNotesFields:
    """Each entry has exactly the four keys with correct values."""

    def test_note_without_area_gives_empty_string(self) -> None:
        """A note without an area gives ''."""
        index = _make_index()
        index.upsert(_note("captures/noarea.md", "No Area"), "body", 1.0)

        result = recent_notes(index.conn, "captures", [])
        assert len(result) == 1
        assert result[0]["area"] == ""

    def test_each_entry_has_exactly_four_keys(self) -> None:
        """Each entry has exactly the four keys."""
        index = _make_index()
        index.upsert(_note("captures/x.md", "X", area="my-area"), "body", 1.0)

        result = recent_notes(index.conn, "captures", [])
        assert set(result[0].keys()) == {"rel", "title", "area", "written"}

    def test_written_for_mtime_zero(self) -> None:
        """Written for mtime=0 is 1970-01-01T00:00:00+00:00."""
        index = _make_index()
        index.upsert(_note("captures/epoch.md", "Epoch"), "body", 0.0)

        result = recent_notes(index.conn, "captures", [])
        assert result[0]["written"] == "1970-01-01T00:00:00+00:00"


class TestRecentNotesTitleCutting:
    """Long titles are cut to LISTED_TITLE_MAX characters."""

    def test_long_title_cut_to_120(self) -> None:
        """A title of 5,000 characters comes back with 120."""
        index = _make_index()
        long_title = "x" * 5000
        index.upsert(_note("captures/long.md", long_title), "body", 1.0)

        result = recent_notes(index.conn, "captures", [])
        assert len(result[0]["title"]) == LISTED_TITLE_MAX
        assert result[0]["title"] == "x" * LISTED_TITLE_MAX


class TestRecentNotesValueError:
    """ValueError for invalid folders."""

    @pytest.mark.parametrize(
        "folder",
        ["notes", "", "captures/", "Drafts"],
    )
    def test_value_error_for_invalid_folders(self, folder: str) -> None:
        """ValueError for notes, '', captures/ and Drafts."""
        index = _make_index()
        with pytest.raises(ValueError):
            recent_notes(index.conn, folder, [])


class TestRecentNotesDraftsFolder:
    """Test with the drafts folder specifically."""

    def test_drafts_folder_works(self) -> None:
        """Drafts folder returns notes from drafts/."""
        index = _make_index()
        index.upsert(_note("drafts/a.md", "A"), "body", 2.0)
        index.upsert(_note("drafts/b.md", "B"), "body", 1.0)

        result = recent_notes(index.conn, "drafts", [])
        assert len(result) == 2
        assert result[0]["rel"] == "drafts/a.md"
        assert result[1]["rel"] == "drafts/b.md"
