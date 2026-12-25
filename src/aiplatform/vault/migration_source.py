"""Reading the internal ``personal.db`` rows that become vault notes (spec v2 7.4, Phase 2).

Read-only: this module never writes the database. Error messages name a table and a row's
position in id order at most, never an id, a title, a domain or a value, because they end up in a
terminal and a log. Queue task mg1 writes the bodies.
"""

import json
import math
import sqlite3
from typing import NoReturn

from aiplatform.vault import migrate


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = conn
    _not_written("mg1-snapshot-notes")
