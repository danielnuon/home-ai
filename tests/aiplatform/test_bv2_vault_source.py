"""The brief's notes from the vault service (bv2): all of a good answer, or nothing."""

import datetime as dt
import sqlite3
from pathlib import Path

import pytest

from aiplatform import ipc
from aiplatform.personal import store, vault_source
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import Note

TASK = {
    "rel": "notes/a.md",
    "cls": "internal",
    "type": "task",
    "title": "Clean the gutter",
    "area": "home-yard",
    "status": "active",
    "due": "2026-02-01",
    "updated": "2026-01-02T03:04:05+00:00",
}
PROJECT = {
    "rel": "projects/b.md",
    "cls": "public",
    "type": "project",
    "title": "Site",
    "area": "",
    "status": None,
    "due": None,
    "updated": None,
}


def _answers(monkeypatch: pytest.MonkeyPatch, answer: object) -> list[tuple[object, ...]]:
    """Make the vault service give ``answer`` (or raise it); returns the calls made."""
    calls: list[tuple[object, ...]] = []

    def call(path: Path, request: object, *, timeout: float) -> object:
        calls.append((path, request, timeout))
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ipc, "call", call)
    return calls


def test_a_good_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every entry becomes a note, in the order sent."""
    calls = _answers(monkeypatch, {"ok": True, "notes": [TASK, PROJECT]})
    assert vault_source.open_notes(Path("/made-up.sock")) == (
        Note(
            rel="notes/a.md",
            cls=DataClass.INTERNAL,
            type="task",
            title="Clean the gutter",
            area="home-yard",
            status="active",
            due=dt.date(2026, 2, 1),
            updated=dt.datetime(2026, 1, 2, 3, 4, 5, tzinfo=dt.UTC),
        ),
        Note(rel="projects/b.md", cls=DataClass.PUBLIC, type="project", title="Site"),
    )
    assert calls == [(Path("/made-up.sock"), {"op": "brief.notes"}, 10.0)]


def test_no_notes_is_not_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty vault gives an empty tuple, not None."""
    _answers(monkeypatch, {"ok": True, "notes": []})
    assert vault_source.open_notes() == ()


@pytest.mark.parametrize(
    "answer",
    [
        {"ok": False, "notes": [TASK]},
        {"ok": 1, "notes": [TASK]},
        {"notes": [TASK]},
        {"ok": True},
        {"ok": True, "notes": {"a": TASK}},
        ConnectionRefusedError(),
        TimeoutError(),
        ValueError("made up"),
    ],
)
def test_no_answer(monkeypatch: pytest.MonkeyPatch, answer: object) -> None:
    """A refusal, another shape or no service gives None."""
    _answers(monkeypatch, answer)
    assert vault_source.open_notes() is None


@pytest.mark.parametrize(
    "change",
    [
        *({key: 5} for key in TASK),
        *({key: None} for key in ("rel", "cls", "type", "title", "area")),
        *({key: ""} for key in ("rel", "type", "title", "due", "updated")),
        {"cls": "restricted"},
        {"cls": "INTERNAL"},
        {"cls": ["internal"]},
        {"due": "soon"},
        {"updated": "yesterday"},
    ],
)
def test_one_bad_entry_drops_the_answer(
    monkeypatch: pytest.MonkeyPatch, change: dict[str, object]
) -> None:
    """A part of an answer is never used."""
    _answers(monkeypatch, {"ok": True, "notes": [PROJECT, TASK | change]})
    assert vault_source.open_notes() is None


@pytest.mark.parametrize("key", sorted(TASK))
def test_a_missing_key_drops_the_answer(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Every key must be sent, also when its value is null."""
    entry = {name: value for name, value in TASK.items() if name != key}
    _answers(monkeypatch, {"ok": True, "notes": [TASK, entry]})
    assert vault_source.open_notes() is None


def test_an_entry_that_is_no_object(monkeypatch: pytest.MonkeyPatch) -> None:
    """A bare string among the entries drops the answer."""
    _answers(monkeypatch, {"ok": True, "notes": [TASK, "notes/a.md"]})
    assert vault_source.open_notes() is None


def _records(*principals: tuple[str, str, str, str | None]) -> store.Records:
    """A store with these principals and, for the first of them, one obligation."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    store.migrate(conn)
    conn.executemany(
        "INSERT INTO principals (id, display_name, relationship, color) VALUES (?, ?, ?, ?)",
        principals,
    )
    if principals:
        conn.execute(
            "INSERT INTO obligations (id, domain, principal, title, rule) "
            "VALUES ('o1', 'home', ?, 'Filter', 'RRULE:FREQ=YEARLY')",
            (principals[0][0],),
        )
    return store.Records(conn)


def _principals(records: store.Records) -> list[tuple[object, ...]]:
    """Every principal with every column."""
    return [tuple(row) for row in records.conn.execute("SELECT * FROM principals ORDER BY id")]


def test_only_principals_are_copied() -> None:
    """The moved tables stay behind, and the source stays open and as it was."""
    source = _records(("p1", "First", "self", "blue"), ("p2", "Second", "parent", None))
    changes = source.conn.total_changes
    copy = vault_source.principals_only(source)
    assert _principals(copy) == _principals(source)
    assert _principals(copy)[0] == ("p1", "First", "self", "blue")
    assert copy.conn.execute("SELECT count(*) FROM obligations").fetchone()[0] == 0
    copy.conn.execute("DELETE FROM principals")
    assert len(_principals(source)) == 2
    assert source.conn.total_changes == changes
    assert source.conn.execute("SELECT count(*) FROM obligations").fetchone()[0] == 1


@pytest.mark.parametrize("others", [(), (("p2", "Second", "parent", None),)])
def test_an_owner_is_added_when_missing(others: tuple[tuple[str, str, str, None], ...]) -> None:
    """The brief always has the Owner's group."""
    copy = vault_source.principals_only(_records(*others))
    assert _principals(copy) == [("owner", "Me", "self", None), *others]
