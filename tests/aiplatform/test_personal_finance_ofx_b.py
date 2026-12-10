"""Tests for parse_ofx (p2b)."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.finance_import import StatementError
from aiplatform.personal.finance_ofx import parse_ofx


def test_lowercase_tags_and_crlf():
    """Lower-case tags parse the same; CRLF parses the same."""
    text = (
        "<OFX>\r\n"
        "  <stmttrn>\r\n"
        "    <dtposted>20261101120000[-5:EST]</dtposted>\r\n"
        "    <trnamt>100.50</trnamt>\r\n"
        "    <name>Coffee Shop</name>\r\n"
        "  </stmttrn>\r\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].date == "2026-11-01"
    assert result.rows[0].amount_cents == 10050
    assert result.rows[0].payee == "Coffee Shop"
    assert result.rows[0].source_row == 1


def test_entity_unescape():
    """&amp; becomes &; &#65; and &foo; are left as is."""
    text = (
        "<OFX>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>10.00</TRNAMT>\n"
        "    <NAME>Joe&amp;Jane</NAME>\n"
        "  </STMTTRN>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261102120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>20.00</TRNAMT>\n"
        "    <NAME>&#65;Corp</NAME>\n"
        "  </STMTTRN>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261103120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>30.00</TRNAMT>\n"
        "    <NAME>&foo;Corp</NAME>\n"
        "  </STMTTRN>\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 3
    assert result.rows[0].payee == "Joe&Jane"
    assert result.rows[1].payee == "&#65;Corp"
    assert result.rows[2].payee == "&foo;Corp"


def test_qfx_header():
    """A QFX header with INTU.BID lines parses."""
    text = (
        '<?OFX OFXHEADER="200" '
        'VERSION="200" SECURITY="NONE" '
        'OLDFILEUID="NONE" NEWFILEUID="NONE"?>\n'
        "<OFX>\n"
        "  <SIGNONMSGSRSV1>\n"
        "    <SONRS>\n"
        "      <STATUS><CODE>0</CODE>"
        "<SEVERITY>INFO</SEVERITY></STATUS>\n"
        "      <DTSERVER>20261101120000[-5:EST]</DTSERVER>\n"
        "      <INTU.BID>12345</INTU.BID>\n"
        "    </SONRS>\n"
        "  </SIGNONMSGSRSV1>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>100.50</TRNAMT>\n"
        "    <NAME>QFX Payee</NAME>\n"
        "  </STMTTRN>\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].payee == "QFX Payee"
    assert result.rows[0].amount_cents == 10050


def test_hostile_input():
    """Hostile DOCTYPE with &e; as payee parses with payee '&e;'."""
    text = (
        '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>\n'
        "<OFX>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>10.00</TRNAMT>\n"
        "    <NAME>&e;</NAME>\n"
        "  </STMTTRN>\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].payee == "&e;"


@given(c=st.integers(min_value=-(10**9), max_value=10**9).filter(lambda x: x != 0))
@settings(max_examples=200)
def test_hypothesis_cents(c):
    """For integer cents c, a one-block file parses to c."""
    formatted = f"{c / 100:.2f}"
    text = (
        "<OFX>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>\n"
        f"    <TRNAMT>{formatted}</TRNAMT>\n"
        "    <NAME>Test</NAME>\n"
        "  </STMTTRN>\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].amount_cents == c


def test_emoji_payee():
    """Emoji payee parses correctly."""
    text = (
        "<OFX>\n"
        "  <STMTTRN>\n"
        "    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>\n"
        "    <TRNAMT>10.00</TRNAMT>\n"
        "    <NAME>\u2615 Coffee</NAME>\n"
        "  </STMTTRN>\n"
        "</OFX>"
    )
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].payee == "\u2615 Coffee"


@pytest.mark.parametrize(
    ("posted", "amount"),
    [("20261301", "1.00"), ("20260230", "1.00"), ("20261101", "1e2"), ("20261101", "NaN"),
     ("20261101", "Infinity"), ("20261101", "--1"), ("20261101", "1 000")],
)  # fmt: skip
def test_bad_dates_and_amounts_raise_statement_error(posted: str, amount: str) -> None:
    """Impossible dates and non-plain decimals are refused."""
    text = f"<OFX><STMTTRN><DTPOSTED>{posted}<TRNAMT>{amount}<NAME>x</STMTTRN></OFX>"
    with pytest.raises(StatementError):
        parse_ofx(text)


def test_entities_unescaped_once() -> None:
    """``&amp;lt;`` is the text ``&lt;``, not ``<``."""
    text = "<OFX><STMTTRN><DTPOSTED>20261101<TRNAMT>-1.00<NAME>A &amp;lt; B</STMTTRN></OFX>"
    assert parse_ofx(text).rows[0].payee == "A &lt; B"


def test_unclosed_transaction_block_refused() -> None:
    """A transaction block without its closing tag is an error, not a silently lost row."""
    text = (
        "<OFX><STMTTRN><DTPOSTED>20261101<TRNAMT>-1.00<NAME>A</STMTTRN>"
        "<STMTTRN><DTPOSTED>20261102<TRNAMT>-2.00<NAME>B</OFX>"
    )
    with pytest.raises(StatementError, match="not closed"):
        parse_ofx(text)
