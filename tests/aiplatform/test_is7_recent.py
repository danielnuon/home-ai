"""Tests for IdeaSessions.recent."""

from datetime import datetime
from pathlib import Path

from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions, to_json


def _make_session(session_id: str, idea: str = "test idea") -> IdeaSession:
    return IdeaSession(id=session_id, idea=idea)


def _now() -> datetime:
    return datetime(2026, 1, 2, 3, 4, 5)


def _write_session(store: Path, session: IdeaSession) -> Path:
    path = store / f"{session.id}.json"
    path.write_text(to_json(session))
    return path


def _make_sessions() -> list[IdeaSession]:
    return [
        _make_session("idea-20260101-010101-aaaaaa"),
        _make_session("idea-20260102-020202-bbbbbb"),
        _make_session("idea-20260103-030303-cccccc"),
    ]


def _make_sess(store: Path) -> IdeaSessions:
    return IdeaSessions(
        store,
        lambda *a, **k: None,
        lambda *a, **k: "",
        lambda *a, **k: "",
        _now,
    )


class TestRecentBasic:
    """Three sessions come back newest id first; limit 2 gives the newest two; limit 0 gives []."""

    def test_three_sessions_newest_first(self, tmp_path: Path) -> None:
        """Three sessions come back newest id first."""
        store = tmp_path / "store"
        store.mkdir()
        for s in _make_sessions():
            _write_session(store, s)

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == [
            "idea-20260103-030303-cccccc",
            "idea-20260102-020202-bbbbbb",
            "idea-20260101-010101-aaaaaa",
        ]

    def test_limit_2(self, tmp_path: Path) -> None:
        """Limit 2 gives the newest two."""
        store = tmp_path / "store"
        store.mkdir()
        for s in _make_sessions():
            _write_session(store, s)

        sess = _make_sess(store)
        result = sess.recent(2)
        assert [s.id for s in result] == [
            "idea-20260103-030303-cccccc",
            "idea-20260102-020202-bbbbbb",
        ]

    def test_limit_0(self, tmp_path: Path) -> None:
        """Limit 0 gives []."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))

        sess = _make_sess(store)
        result = sess.recent(0)
        assert result == []


class TestRecentMissingStore:
    """A missing store gives [] and is not created."""

    def test_missing_store(self, tmp_path: Path) -> None:
        """A missing store gives [] and is not created."""
        store = tmp_path / "store"
        sess = _make_sess(store)
        result = sess.recent(10)
        assert result == []
        assert not store.exists()


class TestRecentSkipped:
    """Skipped files with the good session still returned."""

    def test_non_json_file(self, tmp_path: Path) -> None:
        """A file that isn't JSON is skipped."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        (store / "idea-20260102-020202-bbbbbb.json").write_text("not json")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_non_utf8_bytes(self, tmp_path: Path) -> None:
        """One with bytes that aren't UTF-8 is skipped."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        path = store / "idea-20260102-020202-bbbbbb.json"
        path.write_bytes(b"\xff\xfe")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_version_2(self, tmp_path: Path) -> None:
        """One with version 2 is skipped."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        data = {
            "version": 2,
            "id": "idea-20260102-020202-bbbbbb",
            "idea": "x",
            "turns": [],
            "state": "asking",
            "framed": "",
            "note_rel": "",
            "request_rel": "",
        }
        (store / "idea-20260102-020202-bbbbbb.json").write_text(__import__("json").dumps(data))

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_stored_id_differs_from_name(self, tmp_path: Path) -> None:
        """One whose stored id differs from its name is skipped."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        data = {
            "version": 1,
            "id": "idea-20260102-020202-cccccc",
            "idea": "x",
            "turns": [],
            "state": "asking",
            "framed": "",
            "note_rel": "",
            "request_rel": "",
        }
        (store / "idea-20260102-020202-bbbbbb.json").write_text(__import__("json").dumps(data))

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_folder_named_like_session(self, tmp_path: Path) -> None:
        """A folder named like a session file is skipped."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        (store / "idea-20260102-020202-bbbbbb").mkdir()

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]


class TestRecentSkippedNamesLeaveRoom:
    """Skipped names leave room."""

    def test_broken_newest(self, tmp_path: Path) -> None:
        """With limit 1 and a broken newest file, the next good session is returned."""
        store = tmp_path / "store"
        store.mkdir()
        # Newest file is broken
        (store / "idea-20260103-030303-cccccc.json").write_text("not json")
        # Good older files
        _write_session(store, _make_session("idea-20260102-020202-bbbbbb"))
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))

        sess = _make_sess(store)
        result = sess.recent(1)
        assert [s.id for s in result] == ["idea-20260102-020202-bbbbbb"]


class TestRecentInvalidNames:
    """Names that aren't ids are ignored."""

    def test_notes_json(self, tmp_path: Path) -> None:
        """notes.json is ignored."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        (store / "notes.json").write_text("hello")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_uppercase_hex(self, tmp_path: Path) -> None:
        """idea-20260102-030405-ABCDEF.json is ignored."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        (store / "idea-20260102-030405-ABCDEF.json").write_text("hello")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_tmp_extension(self, tmp_path: Path) -> None:
        """idea-20260102-030405-abcdef.json.tmp is ignored."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        (store / "idea-20260102-030405-abcdef.json.tmp").write_text("hello")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]

    def test_arabic_indic_digits(self, tmp_path: Path) -> None:
        """An id with Arabic-Indic digits (U+0660 to U+0669) is ignored."""
        store = tmp_path / "store"
        store.mkdir()
        _write_session(store, _make_session("idea-20260101-010101-aaaaaa"))
        # Arabic-Indic digits: 0=U+0660, 1=U+0661, etc.
        arabic_id = (
            "idea-\u0662\u0660\u0662\u0666\u0660\u0661\u0660\u0662-"
            "\u0660\u0663\u0660\u0664\u0660\u0665-abcdef.json"
        )
        (store / arabic_id).write_text("hello")

        sess = _make_sess(store)
        result = sess.recent(10)
        assert [s.id for s in result] == ["idea-20260101-010101-aaaaaa"]
