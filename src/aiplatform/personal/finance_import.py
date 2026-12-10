"""``finance.import``: statement exports into the restricted registers, with code (spec 20.9).

Phase 10, decision 232. Parsing lives in ``finance_csv`` and ``finance_ofx``; both return a
`ParsedStatement`. `import_statement` writes one statement for one account: an
``import_batches`` row, the new transactions (each with a history row through ``Records``) and
the closing balance, all in one transaction. No model reads the file; the model only explains.

Duplicates: statements overlap (a monthly export and a 90-day export share rows), and a real
statement can hold two identical rows (two $4.50 coffees on one day at one shop). So a row's
`fingerprints` value is the hash of its date, amount, normalized payee and its occurrence number
among identical rows in the same statement: the second coffee is ``#1`` in every export that
holds both, and so it is added once, not dropped and not doubled.
"""

import hashlib
import re
import sqlite3
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from aiplatform.personal.store import Records

FORMATS = ("csv", "ofx", "qfx")


class StatementError(ValueError):
    """A statement could not be parsed or imported; nothing was written."""


@dataclass(frozen=True)
class ParsedRow:
    """One transaction as a statement states it.

    Attributes:
        date: ``YYYY-MM-DD``.
        amount_cents: Integer cents; negative is money out of the account, never zero.
        payee: The payee or description, stripped; never empty.
        source_row: 1-based position: the line number in a CSV file (header is line 1), or the
            ordinal of the ``STMTTRN`` block in an OFX file.
    """

    date: str
    amount_cents: int
    payee: str
    source_row: int


@dataclass(frozen=True)
class ParsedStatement:
    """A parsed export: its rows and, when it states one, the closing balance."""

    rows: tuple[ParsedRow, ...]
    balance_cents: int | None = None
    balance_date: str | None = None


@dataclass(frozen=True)
class ImportResult:
    """What one `import_statement` call wrote."""

    batch_id: str
    rows_read: int
    rows_added: int
    rows_duplicate: int
    transaction_ids: tuple[str, ...]


def normalized_payee(payee: str) -> str:
    """Casefolded, with runs of whitespace made one space and the ends stripped."""
    return re.sub(r"\s+", " ", payee).strip().casefold()


def fingerprints(rows: Sequence[ParsedRow]) -> list[str]:
    """The dedupe key of each row, in order (see the module docstring).

    Args:
        rows: One statement's rows, in file order.

    Returns:
        One 64-character hex SHA-256 per row.
    """
    seen: Counter[tuple[str, int, str]] = Counter()
    out: list[str] = []
    for row in rows:
        key = (row.date, row.amount_cents, normalized_payee(row.payee))
        occurrence = seen[key]
        seen[key] += 1
        text = f"{key[0]}|{key[1]}|{key[2]}|{occurrence}"
        out.append(hashlib.sha256(text.encode()).hexdigest())
    return out


def import_statement(  # noqa: PLR0913 -- one import's provenance
    records: Records,
    account_id: str,
    statement: ParsedStatement,
    *,
    source_file: str,
    source_sha256: str,
    fmt: str,
    actor: str,
    imported: str,
) -> ImportResult:
    """Write ``statement`` for ``account_id`` in one transaction (``records.transaction()``).

    Steps, in this order, inside ``with records.transaction():``

    1. Refusals, each ``StatementError`` with nothing written: ``fmt`` not in ``FORMATS``; no
       ``accounts`` row ``account_id``; an ``import_batches`` row already has this
       ``account_id`` and ``source_sha256`` (message contains ``"already imported"``).
    2. ``keys = fingerprints(statement.rows)``. A row is a duplicate when ``transactions``
       already has its ``(account_id, fingerprint)``.
    3. Insert the batch with ``records.conn.execute`` (``import_batches`` is not tracked):
       ``id = "imp_" + uuid4().hex[:12]``, the counts, ``imported`` and ``actor``.
    4. For each new row, in order: ``records.insert("transactions", {...}, actor=actor)`` with
       ``account_id``, ``date``, ``amount_cents``, ``payee``, ``batch_id``, ``source_file``,
       ``source_row`` and ``fingerprint``; ``category`` stays NULL (rules categorize later).
    5. When ``statement.balance_cents`` and ``balance_date`` are both set and no ``balances``
       row has this ``(account_id, as_of)``: ``records.insert("balances", ...)`` with
       ``batch_id`` and ``source_file``.

    Args:
        records: ``Records`` over the restricted store (``restricted.restricted_records``).
        account_id: The account the export belongs to; its principal is the rows' principal.
        statement: The parsed export.
        source_file: The file's name as filed in the domain folder.
        source_sha256: SHA-256 of the file's bytes.
        fmt: ``csv``, ``ofx`` or ``qfx``.
        actor: Who imports (a role id, or ``owner``).
        imported: The time, UTC ISO 8601.

    Returns:
        The batch id, the counts and the new transaction ids in row order.

    Raises:
        StatementError: When ``fmt`` is not in ``FORMATS``, the account is unknown, or the file
            was already imported. A row that fails a schema check raises
            ``sqlite3.IntegrityError`` from the insert, and the whole import rolls back.
    """
    with records.transaction():
        # Step 1: Refusals
        if fmt not in FORMATS:
            raise StatementError(f"unsupported format: {fmt}")

        if account_principal(records.conn, account_id) is None:
            raise StatementError(f"unknown account: {account_id}")

        existing = records.conn.execute(
            "SELECT 1 FROM import_batches WHERE account_id = ? AND source_sha256 = ?",
            (account_id, source_sha256),
        ).fetchone()
        if existing is not None:
            raise StatementError("already imported")

        # Step 2: fingerprints and dedup
        keys = fingerprints(statement.rows)
        existing_fps = records.conn.execute(
            "SELECT fingerprint FROM transactions WHERE account_id = ?",
            (account_id,),
        ).fetchall()
        existing_set = {row[0] for row in existing_fps}

        rows_added = 0
        for i, _ in enumerate(statement.rows):
            if keys[i] not in existing_set:
                rows_added += 1

        rows_duplicate = len(statement.rows) - rows_added

        # Step 3: Insert the batch
        batch_id = "imp_" + uuid.uuid4().hex[:12]
        records.conn.execute(
            "INSERT INTO import_batches "
            "(id, account_id, source_file, source_sha256, format, rows_read, rows_added, "
            "rows_duplicate, imported, actor) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                batch_id,
                account_id,
                source_file,
                source_sha256,
                fmt,
                len(statement.rows),
                rows_added,
                rows_duplicate,
                imported,
                actor,
            ),
        )

        # Step 4: Insert new transactions
        transaction_ids: list[str] = []
        for i, row in enumerate(statement.rows):
            if keys[i] not in existing_set:
                tid = records.insert(
                    "transactions",
                    {
                        "account_id": account_id,
                        "date": row.date,
                        "amount_cents": row.amount_cents,
                        "payee": row.payee,
                        "batch_id": batch_id,
                        "source_file": source_file,
                        "source_row": row.source_row,
                        "fingerprint": keys[i],
                    },
                    actor=actor,
                )
                transaction_ids.append(tid)

        # Step 5: Balance
        if statement.balance_cents is not None and statement.balance_date is not None:
            has_balance = records.conn.execute(
                "SELECT 1 FROM balances WHERE account_id = ? AND as_of = ?",
                (account_id, statement.balance_date),
            ).fetchone()
            if has_balance is None:
                records.insert(
                    "balances",
                    {
                        "account_id": account_id,
                        "as_of": statement.balance_date,
                        "balance_cents": statement.balance_cents,
                        "batch_id": batch_id,
                        "source_file": source_file,
                    },
                    actor=actor,
                )

    return ImportResult(
        batch_id=batch_id,
        rows_read=len(statement.rows),
        rows_added=rows_added,
        rows_duplicate=rows_duplicate,
        transaction_ids=tuple(transaction_ids),
    )


def account_principal(conn: sqlite3.Connection, account_id: str) -> str | None:
    """The principal an account (and so its transactions) belongs to, or None."""
    row = conn.execute("SELECT principal FROM accounts WHERE id = ?", (account_id,)).fetchone()
    return None if row is None else str(row[0])
