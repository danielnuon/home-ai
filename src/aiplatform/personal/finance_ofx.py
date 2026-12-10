"""OFX and QFX statement exports into a `ParsedStatement` (spec 20.9; decision 232).

OFX 1.x is SGML: tags often have no closing tag (``<TRNAMT>-12.00`` then a new line). OFX 2.x
is XML with closing tags. QFX is OFX with an Intuit header. One parser reads all three by
looking at tags, not by an XML library, so a hostile file cannot pull in entities.
"""

from typing import NoReturn

from aiplatform.personal.finance_import import ParsedStatement


def _not_written() -> NoReturn:
    """Stand in for a body a queued local-agent task writes (r2); delete once written.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError("written by queue task r2")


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
    """
    _ = text
    _not_written()
