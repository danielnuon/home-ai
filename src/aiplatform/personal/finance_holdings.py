"""Importing investment holdings from a brokerage CSV export (spec 20.9, investing; decision 236).

A holdings export is a snapshot: one row per position on one day. Each import adds the rows
for that day to ``holdings`` through ``Records`` (history and undo) and refuses a day that is
already imported for the account, so a snapshot is never doubled. Quantities are stored in
millionths (``quantity_micro``) and cost basis in cents, both integers; no float ever holds
money or a quantity. Errors are ``finance_import.StatementError`` with a 1-based line number.
"""

from dataclasses import dataclass
from typing import NoReturn

from aiplatform.personal.store import Records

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
    _ = text
    _not_written()


def parse_holdings_csv(text: str, columns: HoldingColumns) -> tuple[ParsedHolding, ...]:
    """Every position in a CSV export, in file order.

    Read with ``csv.DictReader``. The header must contain ``columns.ticker`` and
    ``columns.quantity`` (and ``columns.cost_basis`` when it is not None) or the file is
    refused. Skip rows whose cells are all empty. A row with a different number of cells than
    the header, an invalid ticker, quantity or cost basis (cost basis uses
    ``finance_csv.parse_amount`` and must not be negative), a ticker that appears twice, or
    more than ``MAX_ROWS`` positions is refused with its line number. ``csv.Error`` becomes a
    ``StatementError``.

    Refused with ``StatementError``: the file or a row is refused.

    Args:
        text: The file's text.
        columns: Its headers.

    Returns:
        The positions; empty for a header-only file.
    """
    _ = (text, columns)
    _not_written()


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

    Refused with ``StatementError``: no such account, not an investing account, bad date, or the
    day is already imported.

    Args:
        records: ``Records`` over the restricted store.
        account_id: The investing account.
        as_of: The snapshot's day.
        holdings: From `parse_holdings_csv`.
        source_file: The file's name, for provenance.
        actor: Who imports.

    Returns:
        How many rows were added.
    """
    _ = (records, account_id, as_of, holdings, source_file, actor)
    _not_written()
