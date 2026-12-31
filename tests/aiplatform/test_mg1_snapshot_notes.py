"""The internal tables as rendered notes (mg1): all of them, or a refusal that names a place."""

import re
import sqlite3

import pytest

from aiplatform.personal import store
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import migrate, migration_check, migration_source, notes

RULE = "RRULE:FREQ=YEARLY"
SECRET = "secret-sentinel"


def _add(conn: sqlite3.Connection, table: str, row_id: str, **values: object) -> None:
    """One row with the columns the schema asks for, changed by ``values``."""
    named = {"title": "T"} if table in ("cases", "obligations") else {"name": "N"}
    row: dict[str, object] = {"id": row_id, "domain": "home", "principal": "me"} | named
    if table in ("cases", "projects", "leads"):
        row |= {"status": "open"} if table != "cases" else {}
        row |= {"created": "2026-01-01T00:00:00", "updated": "2026-01-02T00:00:00"}
    row |= {"cases": {"source": "owner"}, "assets": {"kind": "vehicle"}}.get(table, {})
    row |= {"rule": RULE} if table == "obligations" else {}
    row |= values
    marks = ", ".join("?" for _ in row)
    conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})", list(row.values()))


@pytest.fixture
def conn() -> sqlite3.Connection:
    """An empty ``personal.db`` in memory with one principal."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    store.migrate(conn)
    conn.execute("INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)")
    return conn


def _refusal(conn: sqlite3.Connection) -> str:
    """The message of the refusal; it shows nothing of a row, and no transaction stays open."""
    with pytest.raises(migrate.MigrationError) as caught:
        migration_source.snapshot_notes(conn)
    assert SECRET not in str(caught.value)
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    assert not conn.in_transaction
    return str(caught.value)


def test_every_table_becomes_notes(conn: sqlite3.Connection) -> None:
    """One note per row, by table and id, and each reads back."""
    _add(conn, "projects", "p1")
    _add(conn, "obligations", "o1", asset_id=None)
    _add(conn, "assets", "a2")
    _add(conn, "assets", "a1", details_json='{"make": "Acme", "year": 2020, "gone": null}')
    _add(conn, "leads", "l1")
    _add(conn, "cases", "c1")
    before = conn.total_changes
    found = migration_source.snapshot_notes(conn)
    assert [(table, row_id) for table, row_id, _, _ in found] == [
        ("assets", "a1"),
        ("assets", "a2"),
        ("cases", "c1"),
        ("leads", "l1"),
        ("obligations", "o1"),
        ("projects", "p1"),
    ]
    assert "\n- make: Acme\n- year: 2020\n" in found[0][3]
    assert "gone" not in found[0][3]
    for _, _, rel, text in found:
        notes.parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert conn.total_changes == before


def test_an_empty_store(conn: sqlite3.Connection) -> None:
    """No rows, no notes."""
    assert migration_source.snapshot_notes(conn) == []


def test_an_obligation_names_its_asset(conn: sqlite3.Connection) -> None:
    """Also with the longest name and a real id."""
    asset = "0123456789abcdef" * 2
    _add(conn, "assets", asset, name="Water heater " * 5)
    _add(conn, "obligations", "o1", asset_id=asset)
    (_, _, asset_rel, _), (_, _, rel, text) = migration_source.snapshot_notes(conn)
    note = notes.parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert note.asset == asset_rel.rsplit("/", 1)[1].removesuffix(".md")


@pytest.mark.parametrize(
    ("table", "values"),
    [
        ("assets", {"details_json": "[1]"}),
        ("assets", {"details_json": f'{{"a": {{"{SECRET}": 1}}}}'}),
        ("assets", {"domain": "health", "name": SECRET}),
        ("cases", {"domain": "health", "title": SECRET}),
        ("cases", {"domain": SECRET}),
        ("cases", {"due": SECRET}),
        ("obligations", {"rule": SECRET * 40}),
        ("projects", {"due": SECRET}),
    ],
)
def test_the_refused_row_is_named(
    conn: sqlite3.Connection, table: str, values: dict[str, object]
) -> None:
    """The message says which table and which place, so the Owner can find the row."""
    for row_id, changes in (("r3", {}), ("r2", values), ("r1", {})):
        _add(conn, table, row_id, **changes)
    _add(conn, "leads", "l1")
    assert _refusal(conn) == f"{table} row 2 in id order can't become a note"


def test_a_refusal_no_single_row_explains(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When every row is fine by itself the message names none."""

    def refuse(_rows: object) -> None:
        raise migrate.MigrationError(SECRET)

    _add(conn, "cases", "c1")
    monkeypatch.setattr(migration_check, "prepare_notes", refuse)
    assert _refusal(conn) == "the rows can't become notes"


@pytest.mark.parametrize("pragma", ["application_id = 5", "user_version = 99", "user_version = 0"])
def test_the_wrong_file(conn: sqlite3.Connection, pragma: str) -> None:
    """The file is refused before any row is read."""
    _add(conn, "cases", "c1", domain="health")
    conn.execute(f"PRAGMA {pragma}")
    assert re.search("this isn't personal.db", _refusal(conn))


def test_the_callers_settings_stay(conn: sqlite3.Connection) -> None:
    """An open transaction stays open, and the row factory is neither used nor changed."""
    _add(conn, "assets", "a1", details_json='{"make": "Acme"}')
    plain = migration_source.snapshot_notes(conn)
    assert not conn.in_transaction
    conn.row_factory = sqlite3.Row
    conn.execute("BEGIN")
    assert migration_source.snapshot_notes(conn) == plain
    assert conn.in_transaction
    assert conn.row_factory is sqlite3.Row


def test_text_that_is_not_utf8(conn: sqlite3.Connection) -> None:
    """SQLite's own message would show the title."""
    _add(conn, "cases", "c1")
    conn.execute("UPDATE cases SET title = CAST(? AS TEXT)", (SECRET.encode() + b"\xff",))
    assert _refusal(conn) == "the rows can't be read"
