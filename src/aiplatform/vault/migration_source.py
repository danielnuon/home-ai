"""Reading the internal ``personal.db`` rows that become vault notes (spec v2 7.4, Phase 2).

Read-only: this module never writes the database. Error messages name a table and a row's
position in id order at most, never an id, a title, a domain or a value, because they end up in a
terminal and a log. Queue task mg1 writes the bodies.
"""

import sqlite3
from typing import NoReturn


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
