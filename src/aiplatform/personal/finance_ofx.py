"""OFX and QFX statement exports into a `ParsedStatement` (spec 20.9; decision 232)."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from aiplatform.personal.finance_import import ParsedRow, ParsedStatement, StatementError


def _blocks(text: str, tag: str) -> list[str]:
    return re.findall(rf"<{tag}>(.*?)</{tag}>", text, re.DOTALL | re.IGNORECASE)


def _value(block: str, tag: str) -> str | None:
    m = re.search(rf"<{tag}>([^<]*)", block, re.IGNORECASE)
    return m.group(1).strip() if m else None


_ENTITIES = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&apos;": "'"}


def _unescape(text: str) -> str:
    return re.sub(r"&(?:amp|lt|gt|quot|apos);", lambda m: _ENTITIES[m.group(0)], text)


_DECIMAL = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)")
"""A plain decimal: no exponent, NaN, infinity, spaces or second sign."""


def _parse_date(raw: str, i: int) -> str:
    if len(raw) < 8 or not raw[:8].isdigit():
        raise StatementError(f"bad DTPOSTED '{raw}' in block #{i}")
    try:
        return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8])).isoformat()
    except ValueError:
        raise StatementError(f"bad DTPOSTED '{raw}' in block #{i}") from None


def _parse_amount(raw: str, i: int) -> int:
    raw = raw.strip().removeprefix("+")
    if not _DECIMAL.fullmatch(raw):
        raise StatementError(f"bad TRNAMT '{raw}' in block #{i}")
    try:
        d = Decimal(raw)
    except InvalidOperation:
        raise StatementError(f"bad TRNAMT '{raw}' in block #{i}") from None
    if int(d.as_tuple().exponent) < -2:
        raise StatementError(f"TRNAMT has more than 2 decimal places: '{raw}' in block #{i}")
    return int(d * 100)


def _make_row(block: str, i: int) -> ParsedRow | None:
    dt = _value(block, "DTPOSTED")
    amt = _value(block, "TRNAMT")
    if dt is None:
        raise StatementError(f"missing DTPOSTED in block #{i}")
    if amt is None:
        raise StatementError(f"missing TRNAMT in block #{i}")
    date = _parse_date(dt, i)
    cents = _parse_amount(amt, i)
    if cents == 0:
        return None
    name = _value(block, "NAME")
    memo = _value(block, "MEMO")
    if name:
        payee = _unescape(name)
    elif memo:
        payee = _unescape(memo)
    else:
        raise StatementError(f"no NAME or MEMO in block #{i}")
    return ParsedRow(date=date, amount_cents=cents, payee=payee, source_row=i)


def parse_ofx(text: str) -> ParsedStatement:
    """Parse an OFX 1.x (SGML), OFX 2.x (XML) or QFX export.

    Rules:

    - Everything before the first ``<OFX>`` (case-insensitive) is header and ignored.
    - Each ``<STMTTRN>`` ... ``</STMTTRN>`` block is one row; ``source_row`` is its 1-based
      ordinal. A tag's value is the text after ``<TAG>`` up to the next ``<`` or line end,
      stripped. Tag names are case-insensitive.
    - ``DTPOSTED``: the first 8 characters are ``YYYYMMDD`` (time and ``[-5:EST]`` zone parts are
      ignored) and become ``YYYY-MM-DD``.
    - ``TRNAMT``: a plain decimal (``-12.5``, ``100``, ``+3.00``); converted to exact integer cents
      without float; more than two decimal places raises.
    - ``NAME`` is the payee; when absent or empty, ``MEMO``; when both are empty, raise.
    - ``&amp;``, ``&lt;``, ``&gt;``, ``&quot;`` and ``&apos;`` in a payee are unescaped; nothing
      else is (no other entities, no external references).
    - A row with amount zero is skipped.
    - ``<LEDGERBAL>`` gives ``balance_cents`` from ``BALAMT`` and ``balance_date`` from
      ``DTASOF``; without it both are None.
    - A block missing ``DTPOSTED`` or ``TRNAMT``, a bad date or a bad amount raises
      ``StatementError`` (from ``finance_import``) naming the block's ordinal. A file with no
      ``<OFX>`` raises.

    Args:
        text: The file's text.

    Returns:
        The rows in file order and the ledger balance.

    Raises:
        StatementError: The file breaks one of the rules above.
    """
    if not re.search(r"<OFX>", text, re.IGNORECASE):
        raise StatementError("no <OFX> tag found")

    blocks = _blocks(text, "STMTTRN")
    opened = len(re.findall(r"<STMTTRN>", text, re.IGNORECASE))
    if opened != len(blocks):
        raise StatementError(f"{opened - len(blocks)} STMTTRN block(s) are not closed")
    rows: list[ParsedRow] = []
    for i, block in enumerate(blocks, start=1):
        row = _make_row(block, i)
        if row is not None:
            rows.append(row)

    bal_cents: int | None = None
    bal_date: str | None = None
    for lb in _blocks(text, "LEDGERBAL"):
        ba = _value(lb, "BALAMT")
        da = _value(lb, "DTASOF")
        if ba is not None:
            bal_cents = _parse_amount(ba, 0)
        if da is not None:
            bal_date = _parse_date(da, 0)
    return ParsedStatement(rows=tuple(rows), balance_cents=bal_cents, balance_date=bal_date)
