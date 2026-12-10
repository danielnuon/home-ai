"""Importing investment holdings from a brokerage CSV export (spec 20.9, investing; decision 236).

A holdings export is a snapshot: one row per position on one day. Each import adds the rows
for that day to ``holdings`` through ``Records`` (history and undo) and refuses a day that is
already imported for the account, so a snapshot is never doubled. Quantities are stored in
millionths (``quantity_micro``) and cost basis in cents, both integers; no float ever holds
money or a quantity. Errors are ``finance_import.StatementError`` with a 1-based line number.
"""

import re
from dataclasses import dataclass
from typing import NoReturn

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
