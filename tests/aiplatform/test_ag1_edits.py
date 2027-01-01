"""Test that unsafe edit representations are rejected at the store boundary.

Every test uses only temporary files under tmp_path. The module is stubbed, so tests
fail against current behaviour and pass on the reviewer implementation.
"""

import json
import textwrap
from pathlib import Path

import pytest

import aiplatform.aivault.suggestions as s
from aiplatform.aivault.changes import Edit
from aiplatform.aivault.suggestions import Suggestion, SuggestionError
from aiplatform.tool_server.identity import DataClass

GOOD_ID = "sug-20250102-030405-abcdef"
GOOD_AT = "2025-01-02T03:04:05+00:00"
GOOD_DIGEST = "a" * 64
GOOD_EDITS = (Edit("notes/a.md", "old", "new"),)


@pytest.fixture(autouse=True)
def _setup_vault(tmp_path: Path) -> None:
    """Create the _system vault folder with restricted permissions for every test."""
    (tmp_path / "_system").mkdir(mode=0o700, exist_ok=True)


def _make_suggestion(
    edits: tuple[Edit, ...] | None = None,
    kind: str = "note.edit",
    rel: str = "notes/a.md",
    cls: DataClass = DataClass.INTERNAL,
    state: str = "open",
    did: str = "Edited note",
    title: str = "Edit note",
    why: str = "One correction",
    moved: str = "",
    approval: str = "",
    change: str = "",
    problem: str = "",
) -> Suggestion:
    """Return a synthetic suggestion with the given fields."""
    return Suggestion(
        id=GOOD_ID,
        at=GOOD_AT,
        cls=cls,
        kind=kind,
        rel=rel,
        digest=GOOD_DIGEST,
        title=title,
        did=did,
        why=why,
        edits=edits if edits is not None else GOOD_EDITS,
        state=state,
        moved=moved,
        approval=approval,
        change=change,
        problem=problem,
    )


def _save(tmp_path: Path, suggestion: Suggestion) -> None:
    """Save a suggestion via the real API."""
    s.save(tmp_path, suggestion)


def _load(tmp_path: Path, suggestion_id: str = GOOD_ID) -> Suggestion:
    """Load a suggestion via the real API."""
    return s.load(tmp_path, suggestion_id)


def _every(tmp_path: Path) -> list[Suggestion]:
    """List every suggestion via the real API."""
    return s.every(tmp_path)


def _write_json(tmp_path: Path, suggestion_id: str, data: dict) -> None:
    """Write JSON data directly to the suggestions folder."""
    folder = tmp_path / "_system" / s.FOLDER
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    (folder / (suggestion_id + ".json")).write_text(json.dumps(data), encoding="utf-8")


def _make_json(
    edits: list[dict],
    kind: str = "note.edit",
    rel: str = "notes/a.md",
    cls: str = "internal",
    state: str = "open",
    did: str = "Edited note",
    title: str = "Edit note",
    why: str = "One correction",
    moved: str = "",
    approval: str = "",
    change: str = "",
    problem: str = "",
) -> dict:
    """Build a raw JSON dict for a suggestion record."""
    return {
        "version": s.VERSION,
        "id": GOOD_ID,
        "at": GOOD_AT,
        "cls": cls,
        "kind": kind,
        "rel": rel,
        "digest": GOOD_DIGEST,
        "title": title,
        "did": did,
        "why": why,
        "edits": edits,
        "state": state,
        "moved": moved,
        "approval": approval,
        "change": change,
        "problem": problem,
    }


class TestRoundTripGoodSuggestion:
    """A valid suggestion round-trips through save and load."""

    def test_round_trip(self, tmp_path: Path) -> None:
        """A good suggestion saves and loads back unchanged."""
        sug = _make_suggestion()
        _save(tmp_path, sug)
        loaded = _load(tmp_path)
        assert loaded.id == GOOD_ID
        assert loaded.edits == GOOD_EDITS


class TestValidRawSuggestion:
    """A valid raw suggestion written via _write_json round-trips correctly."""

    def test_valid_raw_loads(self, tmp_path: Path) -> None:
        """A valid raw suggestion writes, loads, and appears in every()."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": "old", "after": "new"}])
        _write_json(tmp_path, GOOD_ID, data)
        loaded = _load(tmp_path)
        assert loaded.edits == GOOD_EDITS
        all_sugs = _every(tmp_path)
        assert len(all_sugs) == 1
        assert all_sugs[0].edits == GOOD_EDITS


class TestThreeEditsRefused:
    """Three otherwise-valid, different edits are refused by _load."""

    def test_three_edits_raises(self, tmp_path: Path) -> None:
        """Three edits cause load to raise SuggestionError."""
        data = _make_json(
            edits=[
                {"rel": "notes/a.md", "before": "old1", "after": "new1"},
                {"rel": "notes/a.md", "before": "old2", "after": "new2"},
                {"rel": "notes/a.md", "before": "old3", "after": "new3"},
            ]
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditDamagedNonObject:
    """The edits list contains a non-object element."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A non-object in the edits list causes load to raise SuggestionError."""
        data = _make_json(edits=["not an object"])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_every_returns_empty(self, tmp_path: Path) -> None:
        """every() returns [] when the only record is damaged."""
        data = _make_json(edits=[42])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        assert _every(tmp_path) == []


class TestEditBeforeBool:
    """The before field is set to a boolean."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A boolean before field causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": True, "after": "new"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditBeforeNumber:
    """The before field is set to a number."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A numeric before field causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": 123, "after": "new"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditBothNone:
    """Both before and after are None."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """Both None in an edit causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": None, "after": None}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditAfterSameAsBefore:
    """The after value is the same as before."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """Identical before and after causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": "same", "after": "same"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditExtraKey:
    """An edit object has an extra key."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """An extra key in an edit causes load to raise SuggestionError."""
        data = _make_json(
            edits=[{"rel": "notes/a.md", "before": "old", "after": "new", "extra": "nope"}]
        )
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditMissingKey:
    """An edit object is missing a required key."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A missing key in an edit causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": "old"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditRepeatedKey:
    """An edit object has a repeated key, injected via raw text."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A repeated key in an edit causes load to raise SuggestionError."""
        raw = textwrap.dedent(
            """\
            {
              "version": 1,
              "id": "sug-20250102-030405-abcdef",
              "at": "2025-01-02T03:04:05+00:00",
              "cls": "internal",
              "kind": "note.edit",
              "rel": "notes/a.md",
              "digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
              "title": "Edit note",
              "did": "Edited note",
              "why": "One correction",
              "edits": [{"rel": "notes/a.md", "before": "old", "before": "new", "after": "new"}],
              "state": "open",
              "moved": "",
              "approval": "",
              "change": "",
              "problem": ""
            }"""
        )
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        folder = tmp_path / "_system" / s.FOLDER
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        (folder / (GOOD_ID + ".json")).write_text(raw, encoding="utf-8")
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_repeated_key_with_a_real_edit(self, tmp_path: Path) -> None:
        """A repeated key with a real edit causes load to raise SuggestionError."""
        raw = textwrap.dedent(
            """\
            {
              "version": 1,
              "id": "sug-20250102-030405-abcdef",
              "at": "2025-01-02T03:04:05+00:00",
              "cls": "internal",
              "kind": "note.edit",
              "rel": "notes/a.md",
              "digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
              "title": "Edit note",
              "did": "Edited note",
              "why": "One correction",
              "edits": [{"rel": "notes/a.md", "before": "first", "before": "old", "after": "new"}],
              "state": "open",
              "moved": "",
              "approval": "",
              "change": "",
              "problem": ""
            }"""
        )
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        folder = tmp_path / "_system" / s.FOLDER
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        (folder / (GOOD_ID + ".json")).write_text(raw, encoding="utf-8")
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditNonstringPath:
    """The edit rel field is not a string."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A non-string rel in an edit causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": 123, "before": "old", "after": "new"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditTraversalPath:
    """The edit rel field is a traversal path."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A traversal path in an edit causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "../escape.md", "before": "old", "after": "new"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditOutsideClassPath:
    """The edit rel field references a path outside the class folder."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A path outside the class folder causes load to raise SuggestionError."""
        data = _make_json(edits=[{"rel": "documents/a.md", "before": "old", "after": "new"}])
        # Verify valid record loads before malformed case
        sug = _make_suggestion()
        _save(tmp_path, sug)
        _load(tmp_path)
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditDuplicateEdit:
    """The edits list contains an identical duplicate edit."""

    def test_load_raises(self, tmp_path: Path) -> None:
        """A duplicate edit causes load to raise SuggestionError."""
        data = _make_json(
            edits=[
                {"rel": "notes/a.md", "before": "old", "after": "new"},
                {"rel": "notes/a.md", "before": "old", "after": "new"},
            ]
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestEditDuplicateUnicodePath:
    """Two edits on Unicode-equivalent paths are refused."""

    def test_composed_vs_decomposed_raises(self, tmp_path: Path) -> None:
        """Caf\u00e9.md and cafe\u0301.md with different edits raise SuggestionError."""
        data = _make_json(
            edits=[
                {"rel": "notes/Caf\u00e9.md", "before": "old one", "after": "new one"},
                {"rel": "notes/cafe\u0301.md", "before": "old two", "after": "new two"},
            ]
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_ascii_case_differs_raises(self, tmp_path: Path) -> None:
        """Notes/A.md and notes/a.md with different edits raise SuggestionError."""
        data = _make_json(
            edits=[
                {"rel": "notes/A.md", "before": "old one", "after": "new one"},
                {"rel": "notes/a.md", "before": "old two", "after": "new two"},
            ]
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_equal_before_after_succeeds(self, tmp_path: Path) -> None:
        """Two distinct paths with the same content before and after filing succeed."""
        data = _make_json(
            kind="note.file",
            rel="captures/a.md",
            edits=[
                {"rel": "notes/a.md", "before": None, "after": "same"},
                {"rel": "captures/a.md", "before": "same", "after": None},
            ],
        )
        _write_json(tmp_path, GOOD_ID, data)
        loaded = _load(tmp_path)
        assert len(loaded.edits) == 2
        assert loaded.edits[0].rel == "notes/a.md"
        assert loaded.edits[0].before is None
        assert loaded.edits[0].after == "same"
        assert loaded.edits[1].rel == "captures/a.md"
        assert loaded.edits[1].before == "same"
        assert loaded.edits[1].after is None

    def test_single_composed_succeeds(self, tmp_path: Path) -> None:
        """A single edit with composed name as parent rel succeeds."""
        data = _make_json(
            rel="notes/Caf\u00e9.md",
            edits=[{"rel": "notes/Caf\u00e9.md", "before": "old", "after": "new"}],
        )
        _write_json(tmp_path, GOOD_ID, data)
        loaded = _load(tmp_path)
        assert len(loaded.edits) == 1
        assert loaded.edits[0].rel == "notes/Caf\u00e9.md"

    def test_noop_pair_raises(self, tmp_path: Path) -> None:
        """No-op pair at notes/Caf\u00e9.md and notes/a.md raises SuggestionError."""
        data = _make_json(
            edits=[
                {"rel": "notes/Caf\u00e9.md", "before": "same", "after": "same"},
                {"rel": "notes/a.md", "before": "same", "after": "same"},
            ]
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_single_noop_raises(self, tmp_path: Path) -> None:
        """Single no-op edit at notes/a.md raises SuggestionError."""
        data = _make_json(edits=[{"rel": "notes/a.md", "before": "same", "after": "same"}])
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []


class TestValidNoteCreate:
    """A valid note.create with before=None round-trips correctly."""

    def test_round_trip(self, tmp_path: Path) -> None:
        """A note.create with before=None saves and loads back correctly."""
        sug = _make_suggestion(
            edits=(Edit("notes/b.md", None, "brand new text"),),
            kind="note.create",
            rel="notes/b.md",
        )
        _save(tmp_path, sug)
        loaded = _load(tmp_path)
        assert loaded.kind == "note.create"
        assert loaded.edits[0].rel == "notes/b.md"
        assert loaded.edits[0].before is None
        assert loaded.edits[0].after == "brand new text"


class TestSingleEditRefused:
    """A single Edit with after=None is refused for every note kind."""

    def _refused_kind(self, tmp_path: Path, kind: str) -> None:
        """Save, load and every refuse a single Edit with after=None."""
        sug = _make_suggestion(
            edits=(Edit("notes/a.md", "old", None),),
            kind=kind,
        )
        with pytest.raises(SuggestionError, match=r"The suggestion couldn't be saved\."):
            _save(tmp_path, sug)
        data = _make_json(
            edits=[{"rel": "notes/a.md", "before": "old", "after": None}],
            kind=kind,
        )
        _write_json(tmp_path, GOOD_ID, data)
        with pytest.raises(SuggestionError, match=r"That suggestion can't be read\."):
            _load(tmp_path)
        assert _every(tmp_path) == []

    def test_note_create(self, tmp_path: Path) -> None:
        """note.create with after=None is refused."""
        self._refused_kind(tmp_path, "note.create")

    def test_note_edit(self, tmp_path: Path) -> None:
        """note.edit with after=None is refused."""
        self._refused_kind(tmp_path, "note.edit")

    def test_note_done(self, tmp_path: Path) -> None:
        """note.done with after=None is refused."""
        self._refused_kind(tmp_path, "note.done")

    def test_note_file(self, tmp_path: Path) -> None:
        """note.file with after=None is refused."""
        self._refused_kind(tmp_path, "note.file")


class TestNoteFileMove:
    """A valid note.file move round-trips through save and load."""

    def test_round_trip_captures_to_notes(self, tmp_path: Path) -> None:
        """Moving captures/a.md to notes/a.md saves and loads back."""
        sug = _make_suggestion(
            edits=(
                Edit("notes/a.md", None, "new"),
                Edit("captures/a.md", "old", None),
            ),
            kind="note.file",
            rel="captures/a.md",
        )
        _save(tmp_path, sug)
        loaded = _load(tmp_path)
        assert loaded.kind == "note.file"
        assert loaded.rel == "captures/a.md"
        assert len(loaded.edits) == 2
        assert not (tmp_path / "notes" / "a.md").exists()
        assert not (tmp_path / "captures" / "a.md").exists()


class TestNoteFileMoveRejected:
    """Malformed note.file moves are rejected by save."""

    @pytest.mark.parametrize(
        ("edits", "kind", "rel"),
        [
            (
                (Edit("notes/a.md", None, "new"), Edit("captures/a.md", "old", None)),
                "note.file",
                "wrong/a.md",
            ),
            (
                (Edit("captures/a.md", "old", None), Edit("notes/a.md", None, "new")),
                "note.file",
                "captures/a.md",
            ),
            (
                (Edit("notes/a.md", "old", "new"), Edit("captures/a.md", "old", None)),
                "note.file",
                "captures/a.md",
            ),
            (
                (Edit("notes/b.md", None, "new"), Edit("captures/a.md", "old", None)),
                "note.file",
                "captures/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"), Edit("captures/sub/a.md", "old", None)),
                "note.file",
                "captures/sub/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"), Edit("drafts/a.md", "old", None)),
                "note.file",
                "drafts/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"), Edit("notes/a.md", "old", None)),
                "note.file",
                "notes/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"), Edit("projects/sub/a.md", "old", None)),
                "note.file",
                "projects/sub/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"),),
                "note.file",
                "captures/a.md",
            ),
            (
                (Edit("notes/a.md", None, "new"), Edit("captures/a.md", "old", None)),
                "note.edit",
                "captures/a.md",
            ),
        ],
    )
    def test_rejected(self, tmp_path: Path, edits: tuple[Edit, ...], kind: str, rel: str) -> None:
        """Each malformed note.file move is rejected by save."""
        sug = _make_suggestion(edits=edits, kind=kind, rel=rel)
        with pytest.raises(SuggestionError, match=r"The suggestion couldn't be saved\."):
            _save(tmp_path, sug)

    def test_second_edit_must_remove_the_capture(self, tmp_path: Path) -> None:
        """A second edit that does not remove the capture raises on save."""
        edits = (Edit("notes/a.md", None, "new"), Edit("captures/a.md", "old", "changed"))
        sug = _make_suggestion(edits=edits, kind="note.file", rel="captures/a.md")
        with pytest.raises(SuggestionError, match=r"The suggestion couldn't be saved\."):
            _save(tmp_path, sug)

    def test_move_of_another_capture(self, tmp_path: Path) -> None:
        """A move of another capture file raises on save."""
        edits = (Edit("notes/a.md", None, "new"), Edit("captures/b.md", "old", None))
        sug = _make_suggestion(edits=edits, kind="note.file", rel="captures/a.md")
        with pytest.raises(SuggestionError, match=r"The suggestion couldn't be saved\."):
            _save(tmp_path, sug)
