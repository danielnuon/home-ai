"""Tests for parse_ofx (p2a)."""

import pytest

from aiplatform.personal.finance_import import StatementError
from aiplatform.personal.finance_ofx import parse_ofx

# --- Test 1: SGML gives three rows, source_row 1-3, dates YYYY-MM-DD,
# exact cents, balance 123456 on 2026-11-30 ---

SGML_TEXT = """<?xml version="1.0"?>
<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>100.50</TRNAMT>
    <NAME>Coffee Shop</NAME>
  </STMTTRN>
  <STMTTRN>
    <DTPOSTED>20261115120000[-5:EST]</DTPOSTED>
    <TRNAMT>-200.75</TRNAMT>
    <NAME>Grocery Store</NAME>
  </STMTTRN>
  <STMTTRN>
    <DTPOSTED>20261130120000[-5:EST]</DTPOSTED>
    <TRNAMT>50.00</TRNAMT>
    <NAME>Gas Station</NAME>
  </STMTTRN>
  <LEDGERBAL>
    <BALAMT>1234.56</BALAMT>
    <DTASOF>20261130120000[-5:EST]</DTASOF>
  </LEDGERBAL>
</OFX>
"""


def test_sgml_three_rows():
    """SGML: three rows, source_row 1-3, exact cents, balance 123456."""
    result = parse_ofx(SGML_TEXT)
    assert len(result.rows) == 3
    assert result.rows[0].source_row == 1
    assert result.rows[0].date == "2026-11-01"
    assert result.rows[0].amount_cents == 10050
    assert result.rows[0].payee == "Coffee Shop"

    assert result.rows[1].source_row == 2
    assert result.rows[1].date == "2026-11-15"
    assert result.rows[1].amount_cents == -20075
    assert result.rows[1].payee == "Grocery Store"

    assert result.rows[2].source_row == 3
    assert result.rows[2].date == "2026-11-30"
    assert result.rows[2].amount_cents == 5000
    assert result.rows[2].payee == "Gas Station"

    assert result.balance_cents == 123456
    assert result.balance_date == "2026-11-30"


# --- Test 2: XML gives same kind of result; file without <LEDGERBAL> has None balances ---

XML_TEXT = """<?xml version="1.0"?>
<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>100.50</TRNAMT>
    <NAME>Coffee Shop</NAME>
  </STMTTRN>
</OFX>
"""


def test_xml_no_ledger():
    """XML gives same kind of result; file without <LEDGERBAL> has None balances."""
    result = parse_ofx(XML_TEXT)
    assert len(result.rows) == 1
    assert result.rows[0].source_row == 1
    assert result.rows[0].date == "2026-11-01"
    assert result.rows[0].amount_cents == 10050
    assert result.rows[0].payee == "Coffee Shop"
    assert result.balance_cents is None
    assert result.balance_date is None


# --- Test 3: NAME missing → MEMO used; both empty → StatementError ---


def test_name_missing_memo_used():
    """NAME missing → MEMO used."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>10.00</TRNAMT>
    <MEMO>Utility payment</MEMO>
  </STMTTRN>
</OFX>"""
    result = parse_ofx(text)
    assert result.rows[0].payee == "Utility payment"


def test_both_empty_raises():
    """Both NAME and MEMO empty → StatementError."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>10.00</TRNAMT>
  </STMTTRN>
</OFX>"""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx(text)
    assert "#1" in str(exc_info.value)


# --- Test 4: A zero TRNAMT row is skipped and later rows keep their ordinal ---


def test_zero_row_skipped():
    """A zero TRNAMT row is skipped and later rows keep their ordinal."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>0.00</TRNAMT>
    <NAME>Zero</NAME>
  </STMTTRN>
  <STMTTRN>
    <DTPOSTED>20261102120000[-5:EST]</DTPOSTED>
    <TRNAMT>5.00</TRNAMT>
    <NAME>NonZero</NAME>
  </STMTTRN>
</OFX>"""
    result = parse_ofx(text)
    assert len(result.rows) == 1
    assert result.rows[0].source_row == 2
    assert result.rows[0].payee == "NonZero"


# --- Test 5: Missing DTPOSTED or TRNAMT, TRNAMT 12.345, DTPOSTED 2026 each raise StatementError ---


def test_missing_dtposted_raises():
    """Missing DTPOSTED raises StatementError."""
    text = """<OFX>
  <STMTTRN>
    <TRNAMT>10.00</TRNAMT>
    <NAME>Test</NAME>
  </STMTTRN>
</OFX>"""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx(text)
    assert "#1" in str(exc_info.value)


def test_missing_trnamt_raises():
    """Missing TRNAMT raises StatementError."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <NAME>Test</NAME>
  </STMTTRN>
</OFX>"""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx(text)
    assert "#1" in str(exc_info.value)


def test_trnamt_three_decimal_places_raises():
    """TRNAMT with 3 decimal places raises StatementError."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>20261101120000[-5:EST]</DTPOSTED>
    <TRNAMT>12.345</TRNAMT>
    <NAME>Test</NAME>
  </STMTTRN>
</OFX>"""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx(text)
    assert "#1" in str(exc_info.value)


def test_dtposted_too_short_raises():
    """DTPOSTED too short raises StatementError."""
    text = """<OFX>
  <STMTTRN>
    <DTPOSTED>2026</DTPOSTED>
    <TRNAMT>10.00</TRNAMT>
    <NAME>Test</NAME>
  </STMTTRN>
</OFX>"""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx(text)
    assert "#1" in str(exc_info.value)


# --- Test 6: No <OFX> raises StatementError ---


def test_no_ofx_raises():
    """No <OFX> raises StatementError."""
    with pytest.raises(StatementError) as exc_info:
        parse_ofx("some random text")
    assert "no <OFX>" in str(exc_info.value)
