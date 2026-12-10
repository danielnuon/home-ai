"""CSV statement exports into a `ParsedStatement` (spec 20.9, ``finance.import``; decision 232).

Banks differ: one amount column with signs, or separate debit and credit columns; US dates;
``$1,234.56`` and ``(12.00)`` for negatives. `CsvColumns` names the columns of one export
format; each account's mapping is kept in ``connectors.yaml`` (20.4).
"""

import re
from dataclasses import dataclass
from typing import NoReturn

from aiplatform.personal.finance_import import ParsedStatement


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (p1); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task p1")


@dataclass(frozen=True)
class CsvColumns:
    """Which header names hold what, for one export format.

    Exactly one of ``amount`` or the pair ``debit``/``credit`` is set. With ``amount``, a
    negative value is money out. With ``debit``/``credit``, each row fills one of them (both
    positive) and the debit becomes negative.

    Attributes:
        date: Header of the date column.
        payee: Header of the payee or description column.
        date_format: ``strptime`` format of the date column.
        amount: Header of a signed amount column.
        debit: Header of the money-out column.
        credit: Header of the money-in column.
    """

    date: str
    payee: str
    date_format: str = "%m/%d/%Y"
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None


def parse_amount(text: str) -> int:
    """Integer cents from a statement amount, exactly (no float anywhere).

    Accepts optional surrounding spaces, a leading ``-`` or ``+``, parentheses for a negative
    (``(12.00)``), a ``$`` after the sign or inside the parentheses, thousands commas, and zero,
    one or two decimal places (``12``, ``12.5``, ``12.50``). Anything else raises
    ``StatementError`` (from ``finance_import``), including an empty string, three decimal places,
    letters, and a sign together with parentheses.

    Args:
        text: The cell text.

    Returns:
        The amount in cents, for example ``"-$1,234.5"`` gives ``-123450``.

    Raises:
        StatementError: If the text is not a valid amount format.
    """
    from aiplatform.personal.finance_import import StatementError

    text = text.strip()
    if not text:
        raise StatementError(f"empty amount: {text!r}")

    # Match: optional sign, optional parens, optional $, digits with commas, optional decimal
    # Parentheses indicate negative
    m = re.match(
        r"^(?P<sign>[+-])?"
        r"(?P<parens>\((?P<sign2>[+-])?)?"
        r"(?P<currency>\$)?"
        r"(?P<int>\d{1,3}(?:,\d{3})*|\d+)"
        r"(?:\.(?P<dec>\d{1,2}))?"
        r"(?P<parens_close>\))?$",
        text,
    )
    if not m:
        raise StatementError(f"invalid amount: {text!r}")

    # Validate: no sign + parens together
    if m.group("sign") and m.group("parens"):
        raise StatementError(f"invalid amount: {text!r}")

    # Determine sign
    negative = False
    if m.group("sign") == "-":
        negative = True
    elif m.group("parens"):
        negative = True
        if m.group("sign2") == "-":
            raise StatementError(f"invalid amount: {text!r}")

    # Build the number string without commas
    int_part = m.group("int").replace(",", "")
    dec_part = m.group("dec") or "00"
    # Pad decimal to 2 digits
    dec_part = dec_part.ljust(2, "0")

    # Combine as integer cents
    cents = int(int_part) * 100 + int(dec_part)
    if negative:
        cents = -cents

    return cents


def parse_csv(text: str, columns: CsvColumns) -> ParsedStatement:
    """Parse a whole CSV export with ``csv.DictReader``.

    Rules: the first line is the header; a header named in ``columns`` that is missing raises
    ``StatementError`` naming it. Blank lines are skipped. Each other line gives a ``ParsedRow``
    with ``source_row`` = its line number (header is 1, so the first data line is 2), the date
    as ``YYYY-MM-DD``, the stripped payee and the amount from `parse_amount`. A row whose amount
    is zero is skipped (pending or memo lines); a bad date, empty payee or bad amount raises
    ``StatementError`` naming the line number. CSV exports state no balance, so the result's
    ``balance_cents`` and ``balance_date`` are None.

    Args:
        text: The file's text.
        columns: The export's column mapping.

    Returns:
        The rows in file order.
    """
    _ = (text, columns)
    _not_written()
