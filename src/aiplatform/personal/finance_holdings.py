"""Importing investment holdings from a brokerage CSV export (spec 20.9, investing; decision 236).

A holdings export is a snapshot: one row per position on one day. Each import adds the rows
for that day to ``holdings`` through ``Records`` (history and undo) and refuses a day that is
already imported for the account, so a snapshot is never doubled. Quantities are stored in
millionths (``quantity_micro``) and cost basis in cents, both integers; no float ever holds
money or a quantity. Errors are ``finance_import.StatementError`` with a 1-based line number.
"""

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass

from aiplatform.personal.finance_csv import parse_amount
from aiplatform.personal.finance_import import StatementError
from aiplatform.personal.store import Records

MAX_ROWS = 2000
"""A holdings file with more positions than this is refused."""


QUANTITY = re.compile(r"[0-9]+(?:\.[0-9]{1,6})?")
TICKER = re.compile(r"[A-Z0-9.-]{1,12}")


@dataclass(frozen=True)
class HoldingColumns:
    """Which CSV headers hold what; matched exactly after stripping spaces.

    Attributes:
        ticker: The symbol column.
        quantity: The share count column.
        cost_basis: The total cost basis column, or None when the export has none.
    """

    ticker: str = "Symbol"
    quantity: str = "Quantity"
    cost_basis: str | None = "Cost Basis"


@dataclass(frozen=True)
class ParsedHolding:
    """One position read from the file.

    Attributes:
        ticker: Upper-cased, stripped, non-empty, at most 12 characters of ``A-Z0-9.-``.
        quantity_micro: Shares times 1,000,000, exact; at most 6 decimal places, >= 0.
        cost_basis_cents: Cents, exact; at most 2 decimal places, >= 0; None when the column
            is absent or the cell is empty.
        source_row: The 1-based line of the row in the file (the header is line 1).
    """

    ticker: str
    quantity_micro: int
    cost_basis_cents: int | None
    source_row: int


def parse_quantity(text: str) -> int:
    r"""Shares in millionths from text such as ``"12"``, ``"0.5"``, ``"1,234.000001"``.

    Strip spaces; remove ``,`` thousands separators; then the text must match
    ``[0-9]+(\.[0-9]{1,6})?``. Use ``decimal`` or integer arithmetic, never ``float``.


    Args:
        text: The cell.

    Returns:
        The quantity times 1,000,000.

    Raises:
        StatementError: The text is not such a quantity.
    """
    cleaned = text.strip().replace(",", "")
    if QUANTITY.fullmatch(cleaned) is None:
        raise StatementError(f"not a share quantity: {text.strip()!r}")
    whole, _, frac = cleaned.partition(".")
    return int(whole) * 1_000_000 + int(frac.ljust(6, "0"))


def parse_holdings_csv(text: str, columns: HoldingColumns) -> tuple[ParsedHolding, ...]:
    """Every position in a CSV export, in file order.

    Read with ``csv.DictReader``. The header must contain ``columns.ticker`` and
    ``columns.quantity`` (and ``columns.cost_basis`` when it is not None) or the file is
    refused. Skip rows whose cells are all empty. A row with a different number of cells than
    the header, an invalid ticker, quantity or cost basis (cost basis uses
    ``finance_csv.parse_amount`` and must not be negative), a ticker that appears twice, or
    more than ``MAX_ROWS`` positions is refused with its line number. ``csv.Error`` becomes a
    ``StatementError``.


    Args:
        text: The file's text.
        columns: Its headers.

    Returns:
        The positions; empty for a header-only file.

    Raises:
        StatementError: The file or a row is refused.
    """
    reader = csv.DictReader(io.StringIO(text))
    try:
        header = [name.strip() for name in reader.fieldnames or []]
        wanted = [columns.ticker, columns.quantity]
        wanted += [columns.cost_basis] if columns.cost_basis is not None else []
        missing = [name for name in wanted if name not in header]
        if missing:
            raise StatementError(f"line 1: missing column {missing[0]!r}")
        found: list[ParsedHolding] = []
        seen: dict[str, int] = {}
        for row in reader:
            line = reader.line_num
            cells = [row[name] for name in reader.fieldnames or []]
            if None in row or any(cell is None for cell in cells):
                raise StatementError(f"line {line}: wrong number of cells")
            if not any(cell.strip() for cell in cells if cell is not None):
                continue
            found.append(_holding(_by_name(row), columns, line))
            ticker = found[-1].ticker
            if ticker in seen:
                raise StatementError(f"line {line}: {ticker} also on line {seen[ticker]}")
            seen[ticker] = line
            if len(found) > MAX_ROWS:
                raise StatementError(f"line {line}: more than {MAX_ROWS} positions")
    except csv.Error as exc:
        raise StatementError(f"line {reader.line_num}: {exc}") from exc
    return tuple(found)


def _by_name(row: dict[str, str]) -> dict[str, str]:
    """The row keyed by stripped header names."""
    return {name.strip(): value for name, value in row.items()}


def _holding(row: dict[str, str], columns: HoldingColumns, line: int) -> ParsedHolding:
    """One row as a position, or a ``StatementError`` naming ``line``."""
    ticker = row[columns.ticker].strip().upper()
    if TICKER.fullmatch(ticker) is None:
        raise StatementError(f"line {line}: not a ticker: {ticker!r}")
    try:
        quantity = parse_quantity(row[columns.quantity])
        cost = None
        if columns.cost_basis is not None and row[columns.cost_basis].strip():
            cost = parse_amount(row[columns.cost_basis])
    except StatementError as exc:
        raise StatementError(f"line {line}: {exc}") from exc
    if cost is not None and cost < 0:
        raise StatementError(f"line {line}: negative cost basis")
    return ParsedHolding(ticker, quantity, cost, line)


def import_holdings(  # noqa: PLR0913 -- one snapshot's provenance
    records: Records,
    account_id: str,
    as_of: str,
    holdings: tuple[ParsedHolding, ...],
    *,
    source_file: str,
    actor: str,
) -> int:
    """Add one day's positions for an account, all or none, in one ``records.transaction()``.

    The account must exist and have ``domain = 'investing'``; ``as_of`` must be a real
    ``YYYY-MM-DD`` date; the account must have no ``holdings`` row on ``as_of`` yet. Each
    position becomes ``records.insert("holdings", {...}, actor=actor)`` with ``account_id``,
    ``as_of``, ``ticker``, ``quantity_micro``, ``cost_basis_cents``, ``source_file`` and
    ``source_row``.


    Args:
        records: ``Records`` over the restricted store.
        account_id: The investing account.
        as_of: The snapshot's day.
        holdings: From `parse_holdings_csv`.
        source_file: The file's name, for provenance.
        actor: Who imports.

    Returns:
        How many rows were added.

    Raises:
        StatementError: The account, the date or the day is refused.
    """
    account = records.conn.execute(
        "SELECT domain FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()
    if account is None or account["domain"] != "investing":
        raise StatementError(f"{account_id} is not an investing account")
    try:
        real = len(as_of) == 10 and dt.date.fromisoformat(as_of).isoformat() == as_of
    except ValueError:
        real = False
    if not real:
        raise StatementError(f"not a date: {as_of!r}")
    taken = records.conn.execute(
        "SELECT 1 FROM holdings WHERE account_id = ? AND as_of = ? LIMIT 1", (account_id, as_of)
    ).fetchone()
    if taken is not None:
        raise StatementError(f"{account_id} already has holdings on {as_of}")
    with records.transaction():
        for item in holdings:
            values = {"account_id": account_id, "as_of": as_of, "ticker": item.ticker,
                      "quantity_micro": item.quantity_micro,
                      "cost_basis_cents": item.cost_basis_cents,
                      "source_file": source_file, "source_row": item.source_row}  # fmt: skip
            records.insert("holdings", values, actor=actor)
    return len(holdings)
