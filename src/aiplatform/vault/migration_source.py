"""Reading the internal ``personal.db`` rows that become vault notes (spec v2 7.4, Phase 2).

Read-only: this module never writes the database. Error messages name a table and a row's
position in id order at most, never an id, a title, a domain or a value, because they end up in a
terminal and a log.
"""

import json
import math
import sqlite3

from aiplatform.personal import schema
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import migrate, migration_check, notes

_ROW_ERRORS = (AttributeError, KeyError, TypeError, ValueError, RecursionError)
"""What a row that can't become a note raises; ``MigrationError`` and ``NoteError`` are here too."""


def _details(text: str) -> dict[str, object]:
    """Parse an asset's details JSON string into a dict.

    Parses ``text`` as JSON with ``object_pairs_hook`` to reject repeated keys and
    ``parse_constant`` to reject NaN/Infinity. Null values are omitted.  Every non-null
    value must be text, a number, true, false or null.

    Args:
        text: A JSON string representing an object.

    Returns:
        A dict with every non-null value from the parsed object.

    Raises:
        migrate.MigrationError: If the JSON is invalid, contains repeated keys,
            NaN/Infinity, or unsupported value types.
    """
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_check_pairs,
            parse_constant=lambda x: (_ for _ in ()).throw(migrate.MigrationError("bad details")),
        )
    except RecursionError:
        raise migrate.MigrationError("bad details") from None
    except migrate.MigrationError:
        raise
    except (json.JSONDecodeError, ValueError, TypeError):
        raise migrate.MigrationError("bad details") from None

    if not isinstance(parsed, dict):
        raise migrate.MigrationError("bad details") from None

    return parsed


def _check_value(value: object) -> None:
    """Raise MigrationError for a value that is not allowed."""
    if isinstance(value, float) and (
        math.isnan(value) or value == float("inf") or value == float("-inf")
    ):
        raise migrate.MigrationError("bad details") from None
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise migrate.MigrationError("bad details") from None


def _check_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    seen: set[str] = set()
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in seen:
            raise migrate.MigrationError("bad details") from None
        seen.add(key)
        _check_value(key)
        if value is None:
            continue
        if not isinstance(value, (str, int, float, bool)):
            raise migrate.MigrationError("bad details") from None
        _check_value(value)
        result[key] = value
    return result


def _rows(conn: sqlite3.Connection) -> list[tuple[str, dict[str, object]]]:
    """Read every row of the tables in ``migrate.FOLDERS``, sorted by table then id.

    Uses one cursor with ``row_factory = None`` and reads column names from
    ``cur.description``.  Values stay as-is; ``details_json`` is not parsed here.

    Args:
        conn: An open sqlite3 connection.

    Returns:
        A list of ``(table_name, row_dict)`` pairs, sorted by table name then id.

    Raises:
        sqlite3.OperationalError: If a table does not exist.
    """
    tables = sorted(migrate.FOLDERS.keys())
    result: list[tuple[str, dict[str, object]]] = []

    # Track transaction state
    had_transaction = conn.in_transaction
    if not had_transaction:
        conn.execute("BEGIN")

    try:
        cur = conn.cursor()
        cur.row_factory = None
        for table in tables:
            cur.execute(f"SELECT * FROM {table} ORDER BY id")
            col_names = [desc[0] for desc in cur.description]
            for row in cur.fetchall():
                result.append((table, dict(zip(col_names, row, strict=False))))
    except sqlite3.OperationalError:
        raise
    finally:
        if not had_transaction:
            conn.execute("ROLLBACK")

    return result


def _numbered(
    rows: list[tuple[str, dict[str, object]]],
) -> list[tuple[str, int, dict[str, object]]]:
    """The rows with each one's place in its table, counted from 1."""
    counts: dict[str, int] = {}
    numbered = []
    for table, row in rows:
        counts[table] = counts.get(table, 0) + 1
        numbered.append((table, counts[table], row))
    return numbered


def _refusal(table: str, number: int) -> migrate.MigrationError:
    """The error for one row; it says where the row is and nothing that it holds."""
    return migrate.MigrationError(f"{table} row {number} in id order can't become a note")


def _first_refused(rows: list[tuple[str, int, dict[str, object]]]) -> migrate.MigrationError:
    """The error for the first row that can't be rendered by itself."""
    for table, number, row in rows:
        try:
            migrate.render(table, row, asset_slugs={})
        except _ROW_ERRORS:
            return _refusal(table, number)
    return migrate.MigrationError("the rows can't become notes")


def snapshot_notes(conn: sqlite3.Connection) -> list[tuple[str, str, str, str]]:
    """Every row of the five internal tables as a rendered note, from one view of the data.

    In order:

    1. Refuse the wrong file before reading any row: ``PRAGMA application_id`` must be 0 and
       ``PRAGMA user_version`` must equal ``len(aiplatform.personal.schema.MIGRATIONS)``.
    2. Read all rows of the tables in ``aiplatform.vault.migrate.FOLDERS`` inside one
       transaction. If the caller is already in one, use it and leave it open; otherwise
       ``BEGIN`` first and ``ROLLBACK`` at the end, also after an error.
    3. Turn each row into a plain dict by column name, whatever ``conn.row_factory`` is (it is
       not changed). An asset's ``details_json`` is parsed: it must be a JSON object with no
       repeated key and no NaN or Infinity, and every value must be text, a number, true, false
       or null. Null values hold nothing and are left out.
    4. ``aiplatform.vault.migration_check.prepare_notes`` renders and orders them.
    5. Every note must read back through ``aiplatform.vault.notes.parse_note`` with its own
       ``rel`` and class internal, so no note is written that the indexer would then refuse.

    A refusal about one row says which: ``"obligations row 3 in id order can't become a note"``,
    counting from 1, so the Owner can find and correct it. When ``prepare_notes`` refuses the
    batch without saying why, the first row that ``migrate.render`` refuses on its own is named.

    Args:
        conn: An open connection to ``personal.db``; it stays open.

    Returns:
        ``(table, row id, rel, text)`` per row, sorted by table then id.

    Raises:
        MigrationError: The wrong file, a row outside the internal domains, bad details, or a
            note that doesn't read back.
    """  # noqa: DOC503 the helpers make a MigrationError
    cur = conn.cursor()
    cur.row_factory = None
    application = cur.execute("PRAGMA application_id").fetchone()[0]
    version = cur.execute("PRAGMA user_version").fetchone()[0]
    if application != 0 or version != len(schema.MIGRATIONS):
        raise migrate.MigrationError("this isn't personal.db at the version this code knows")
    try:
        rows = _numbered(_rows(conn))
    except sqlite3.Error:  # Its message can hold a value of the row.
        raise migrate.MigrationError("the rows can't be read") from None
    for table, number, row in rows:
        if table == "assets":
            try:
                row["details_json"] = _details(str(row["details_json"]))
            except _ROW_ERRORS:
                raise _refusal(table, number) from None
    try:
        rendered = migration_check.prepare_notes((table, row) for table, _, row in rows)
    except _ROW_ERRORS:
        raise _first_refused(rows) from None
    numbers = {(table, str(row["id"])): number for table, number, row in rows}
    for table, row_id, rel, text in rendered:
        try:
            notes.parse_note(text, rel=rel, cls=DataClass.INTERNAL)
        except _ROW_ERRORS:
            raise _refusal(table, numbers[table, row_id]) from None
    return rendered
