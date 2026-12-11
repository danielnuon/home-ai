"""Importing investment holdings from a brokerage CSV export (spec 20.9, investing; decision 236).

A holdings export is a snapshot: one row per position on one day. Each import adds the rows
for that day to ``holdings`` through ``Records`` (history and undo) and refuses a day that is
already imported for the account, so a snapshot is never doubled. Quantities are stored in
millionths (``quantity_micro``) and cost basis in cents, both integers; no float ever holds
money or a quantity. Errors are ``finance_import.StatementError`` with a 1-based line number.
"""

import re
from dataclasses import dataclass
from typing import NoReturn, cast

from aiplatform.personal.finance_csv import parse_amount
from aiplatform.personal.finance_import import StatementError
from aiplatform.personal.store import Records  # noqa: F401

MAX_ROWS = 2000
"""A holdings file with more positions than this is refused."""


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (hd1, hd2); delete once written.

    Refused with ``StatementError``: notImplementedError: Always.
    """
    raise NotImplementedError("written by queue tasks hd1 and hd2")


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

    Refused with ``StatementError``: empty, negative, more than 6 decimals, or not a number
    (including ``nan``, ``inf`` and exponents such as ``1e3``).

    Args:
        text: The cell.

    Returns:
        The quantity times 1,000,000.
    """
    stripped = text.strip()
    if not stripped:
        raise StatementError("empty quantity")
    no_commas = stripped.replace(",", "")
    match = re.fullmatch(r"[0-9]+(\.[0-9]{1,6})?", no_commas)
    if match is None:
        raise StatementError(f"invalid quantity: {text!r}")
    if "." in no_commas:
        integer_part, decimal_part = no_commas.split(".")
        # Pad or truncate decimal to 6 digits
        decimal_part = decimal_part.ljust(6, "0")[:6]
        quantity_micro = int(integer_part) * 1000000 + int(decimal_part)
    else:
        quantity_micro = int(no_commas) * 1000000
    return quantity_micro


def _process_holding_row(
    row: dict[str, str | None],
    ticker_key: str,
    quantity_key: str,
    cost_basis_key: str | None,
    line_num: int,
) -> ParsedHolding:
    """Process a single CSV row into a ParsedHolding."""
    ticker = cast(str, row[ticker_key]).strip().upper()
    if not ticker:
        raise StatementError(f"line {line_num}: empty ticker")
    ticker_re = re.compile(r"^[A-Z0-9.\-]{1,12}$")
    if not ticker_re.match(ticker):
        raise StatementError(f"line {line_num}: invalid ticker: {ticker!r}")

    quantity_micro = parse_quantity(cast(str, row[quantity_key]))

    cost_basis_cents: int | None = None
    if cost_basis_key is not None:
        cell = cast(str, row[cost_basis_key]).strip()
        if cell:
            cost_basis_cents = parse_amount(cell)

    return ParsedHolding(
        ticker=ticker,
        quantity_micro=quantity_micro,
        cost_basis_cents=cost_basis_cents,
        source_row=line_num,
    )


def parse_holdings_csv(
    text: str, columns: HoldingColumns | None = None
) -> tuple[ParsedHolding, ...]:
    """Parse a holdings CSV export into ``ParsedHolding`` rows.

    The first line is the header; each subsequent non-blank line becomes a
    ``ParsedHolding`` with ``source_row`` equal to its 1-based line number
    (header is line 1).

    Ticker: stripped, upper-cased, at most 12 characters, matching ``[A-Z0-9.-]+``.
    Quantity: parsed via :func:`parse_quantity` (millionths).
    Cost basis: parsed via :func:`aiplatform.personal.finance_csv.parse_amount`
    (cents); ``None`` when the column is absent or the cell is empty.

    Blank rows (all cells empty after stripping) are skipped.

    Args:
        text: The CSV file text.
        columns: Column mapping; defaults to ``HoldingColumns()``.

    Returns:
        A tuple of ``ParsedHolding`` in file order.

    Raises:
        StatementError: If a required header is missing, or a row has an invalid
            ticker, quantity, or cost basis.
    """
    if columns is None:
        columns = HoldingColumns()

    import csv
    import io

    reader = csv.DictReader(io.StringIO(text))

    # Check required headers
    if reader.fieldnames is None:
        raise StatementError("empty CSV")
    stripped_fields = [f.strip() for f in reader.fieldnames]
    for col_name in (columns.ticker, columns.quantity):
        if col_name not in stripped_fields:
            raise StatementError(f"missing header: {col_name!r}")

    # Map stripped header names to original fieldnames
    field_map = {}
    for orig, stripped in zip(reader.fieldnames, stripped_fields, strict=False):
        field_map[stripped] = orig

    ticker_key = field_map[columns.ticker]
    quantity_key = field_map[columns.quantity]
    cost_basis_key = field_map.get(columns.cost_basis) if columns.cost_basis else None

    rows: list[ParsedHolding] = []

    try:
        for row in reader:
            line_num = reader.line_num
            # Skip blank rows (all cells empty after stripping)
            if any(v is None for v in row.values()):
                raise StatementError(f"wrong number of columns at line {line_num}")
            if not any(v.strip() for v in row.values()):
                continue

            parsed = _process_holding_row(row, ticker_key, quantity_key, cost_basis_key, line_num)
            rows.append(parsed)
    except csv.Error as exc:
        raise StatementError(f"malformed CSV near line {reader.line_num}: {exc}") from exc

    return tuple(rows)
