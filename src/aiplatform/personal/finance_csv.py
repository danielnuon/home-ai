"""CSV statement exports into a `ParsedStatement` (spec 20.9, ``finance.import``; decision 232).

Banks differ: one amount column with signs, or separate debit and credit columns; US dates;
``$1,234.56`` and ``(12.00)`` for negatives. `CsvColumns` names the columns of one export
format; each account's mapping is kept in ``connectors.yaml`` (20.4).
"""

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from aiplatform.personal.finance_import import ParsedRow, ParsedStatement, StatementError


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

    # Validate: no sign + parens together, and parentheses come in pairs
    if bool(m.group("parens")) != bool(m.group("parens_close")):
        raise StatementError(f"invalid amount: {text!r}")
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


def _parse_row_amount(row: dict[str, str], columns: CsvColumns) -> int:
    """Return the amount in cents for one row."""
    if columns.amount is not None:
        try:
            return parse_amount(row[columns.amount])
        except StatementError as exc:
            raise StatementError(str(exc)) from exc
    if columns.debit is not None and columns.credit is not None:
        try:
            debit_text = row[columns.debit].strip()
            credit_text = row[columns.credit].strip()
            debit_cents = parse_amount(debit_text) if debit_text else 0
            credit_cents = parse_amount(credit_text) if credit_text else 0
        except StatementError as exc:
            raise StatementError(str(exc)) from exc
        return -debit_cents + credit_cents
    raise StatementError("no amount column configured")


def _parse_date(cell: str, fmt: str, line_num: int) -> str:
    """Parse a date cell and return ISO format string."""
    try:
        return datetime.strptime(cell.strip(), fmt).date().isoformat()
    except (ValueError, KeyError) as exc:
        raise StatementError(f"bad date at line {line_num}") from exc


def _parse_payee(cell: str, line_num: int) -> str:
    """Parse and validate a payee cell."""
    payee = cell.strip()
    if not payee:
        raise StatementError(f"empty payee at line {line_num}")
    return payee


def _process_row(row: dict[str, str], columns: CsvColumns, line_num: int) -> ParsedRow | None:
    """Parse one CSV row into a ParsedRow, or skip it. Returns None for zero-amount rows."""
    # Parse date
    date_str = _parse_date(row[columns.date], columns.date_format, line_num)

    # Parse payee
    payee = _parse_payee(row[columns.payee], line_num)

    # Parse amount
    try:
        amount_cents = _parse_row_amount(row, columns)
    except StatementError as exc:
        raise StatementError(f"bad amount at line {line_num}") from exc

    # Skip zero-amount rows
    if amount_cents == 0:
        return None

    return ParsedRow(
        date=date_str,
        amount_cents=amount_cents,
        payee=payee,
        source_row=line_num,
    )


def _check_headers(fieldnames: Sequence[str] | None, columns: CsvColumns) -> None:
    """Raise ``StatementError`` naming the first header in ``columns`` that the file lacks."""
    if fieldnames is None:
        raise StatementError(f"missing header: {columns.date!r}")
    for name in (columns.date, columns.payee):
        if name not in fieldnames:
            raise StatementError(f"missing header: {name!r}")
    if columns.amount is not None and columns.amount not in fieldnames:
        raise StatementError(f"missing header: {columns.amount!r}")
    if columns.debit is not None and columns.debit not in fieldnames:
        raise StatementError(f"missing header: {columns.debit!r}")
    if columns.credit is not None and columns.credit not in fieldnames:
        raise StatementError(f"missing header: {columns.credit!r}")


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

    Raises:
        StatementError: If a required header is missing, or a row has a bad date, empty payee,
            or bad amount.
    """
    reader = csv.DictReader(io.StringIO(text))
    rows: list[ParsedRow] = []

    # Check required headers
    _check_headers(reader.fieldnames, columns)

    try:
        for row in reader:
            line_num = reader.line_num
            if None in row or any(v is None for v in row.values()):
                raise StatementError(f"wrong number of columns at line {line_num}")
            if not any(v.strip() for v in row.values()):
                continue
            parsed = _process_row(row, columns, line_num)
            if parsed is not None:
                rows.append(parsed)
    except csv.Error as exc:
        raise StatementError(f"malformed CSV near line {reader.line_num}: {exc}") from exc

    return ParsedStatement(rows=tuple(rows))


DATE_HEADERS = ("transaction date", "trans. date", "date", "posting date", "posted date")
PAYEE_HEADERS = ("description", "payee", "merchant", "name", "memo")
AMOUNT_HEADERS = ("amount",)
DEBIT_HEADERS = ("debit", "withdrawal", "withdrawals")
CREDIT_HEADERS = ("credit", "deposit", "deposits")
"""Header names `detect_columns` knows, compared stripped and casefolded, earliest first."""

DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%d/%m/%Y")
"""Date formats `detect_columns` tries, in order; the first that reads every sampled date wins."""

DATE_SAMPLE = 50
"""How many data lines `detect_columns` reads to choose a date format."""


def _pick(fieldnames: Sequence[str], known: Sequence[str]) -> str | None:
    """The file's own header for the earliest name in ``known`` that it has, or None."""
    by_name: dict[str, str] = {}
    for name in fieldnames:
        by_name.setdefault(name.strip().casefold(), name)
    for want in known:
        if want in by_name:
            return by_name[want]
    return None


def _date_format(dates: Sequence[str]) -> str:
    """The first of `DATE_FORMATS` that reads every date in ``dates``."""
    for fmt in DATE_FORMATS:
        try:
            for cell in dates:
                datetime.strptime(cell.strip(), fmt)
        except ValueError:
            continue
        return fmt
    raise StatementError("the dates are in a format Brain doesn't read")


def detect_columns(text: str) -> CsvColumns:
    """Choose the `CsvColumns` for a bank's CSV export from its header line (decision 255).

    The date and payee columns are the first known names the header has (`DATE_HEADERS`,
    `PAYEE_HEADERS`). An ``Amount`` column wins over a debit/credit pair; a pair needs both
    halves. The date format is the first of `DATE_FORMATS` that reads the non-empty date cells
    of the first `DATE_SAMPLE` data lines (``%m/%d/%Y`` when there are none).

    Args:
        text: The whole file.

    Returns:
        The mapping to pass to `parse_csv`.

    Raises:
        StatementError: No header line, a date, payee or amount column it can't find (the
            message lists the headers it saw), or dates in no known format.
    """
    reader = csv.DictReader(io.StringIO(text))
    fieldnames = reader.fieldnames
    if not fieldnames:
        raise StatementError("the file has no header line")
    date = _pick(fieldnames, DATE_HEADERS)
    payee = _pick(fieldnames, PAYEE_HEADERS)
    amount = _pick(fieldnames, AMOUNT_HEADERS)
    debit = _pick(fieldnames, DEBIT_HEADERS)
    credit = _pick(fieldnames, CREDIT_HEADERS)
    if date is None or payee is None or (amount is None and (debit is None or credit is None)):
        seen = ", ".join(name.strip() for name in fieldnames)[:200]
        msg = f"couldn't find the date, description and amount columns (headers: {seen})"
        raise StatementError(msg)
    dates: list[str] = []
    try:
        for row in reader:
            if len(dates) >= DATE_SAMPLE:
                break
            cell = row.get(date)
            if isinstance(cell, str) and cell.strip():
                dates.append(cell)
    except csv.Error as exc:
        raise StatementError(f"bad CSV at line {reader.line_num}") from exc
    fmt = _date_format(dates) if dates else DATE_FORMATS[0]
    if amount is not None:
        return CsvColumns(date=date, payee=payee, date_format=fmt, amount=amount)
    return CsvColumns(date=date, payee=payee, date_format=fmt, debit=debit, credit=credit)
