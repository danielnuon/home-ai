"""Tests for parse_csv in finance_csv (p1b)."""

import pytest

from aiplatform.personal.finance_csv import CsvColumns, parse_amount, parse_csv
from aiplatform.personal.finance_import import StatementError


# Test 1: Signed-amount CSV
def test_signed_amount_csv():
    """A signed-amount CSV gives three rows with source_row 2,3,4."""
    text = (
        "Date,Description,Amount\n"
        "01/15/2024,Coffee Shop,-12.50\n"
        "01/16/2024,Salary,3000.00\n"
        "01/17/2024,Grocery Store,-85.30\n"
    )
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    result = parse_csv(text, columns)

    assert len(result.rows) == 3
    assert result.rows[0].source_row == 2
    assert result.rows[0].date == "2024-01-15"
    assert result.rows[0].payee == "Coffee Shop"
    assert result.rows[0].amount_cents == -1250
    assert result.rows[1].source_row == 3
    assert result.rows[1].date == "2024-01-16"
    assert result.rows[1].payee == "Salary"
    assert result.rows[1].amount_cents == 300000
    assert result.rows[2].source_row == 4
    assert result.rows[2].date == "2024-01-17"
    assert result.rows[2].payee == "Grocery Store"
    assert result.rows[2].amount_cents == -8530
    assert result.balance_cents is None
    assert result.balance_date is None


# Test 2: Debit/credit CSV
def test_debit_credit_csv():
    """A debit of 45.10 gives -4510, a credit of 100.00 gives 10000."""
    text = (
        "Date,Description,Debit,Credit\n"
        "01/15/2024,ATM Withdrawal,45.10,\n"
        "01/16/2024,Direct Deposit,,100.00\n"
    )
    columns = CsvColumns(date="Date", payee="Description", debit="Debit", credit="Credit")
    result = parse_csv(text, columns)

    assert len(result.rows) == 2
    assert result.rows[0].amount_cents == -4510
    assert result.rows[1].amount_cents == 10000


# Test 3: Blank line in the middle
def test_blank_line_skipped():
    """A blank line in the middle is skipped and the next row keeps its real line number."""
    text = "Date,Description,Amount\n01/15/2024,Coffee,-12.50\n\n01/17/2024,Grocery,-85.30\n"
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    result = parse_csv(text, columns)

    assert len(result.rows) == 2
    assert result.rows[0].source_row == 2
    assert result.rows[1].source_row == 4


# Test 4: Zero-amount row is skipped
def test_zero_amount_skipped():
    """A zero-amount row is skipped."""
    text = (
        "Date,Description,Amount\n"
        "01/15/2024,Coffee,-12.50\n"
        "01/16/2024,Memo,0.00\n"
        "01/17/2024,Grocery,-85.30\n"
    )
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    result = parse_csv(text, columns)

    assert len(result.rows) == 2
    assert result.rows[0].source_row == 2
    assert result.rows[1].source_row == 4


# Test 5: Missing header raises StatementError
def test_missing_header():
    """A missing header raises StatementError whose message contains the header name."""
    text = "Date,Description\n01/15/2024,Coffee,-12.50\n"
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    with pytest.raises(StatementError) as exc_info:
        parse_csv(text, columns)
    assert "Amount" in str(exc_info.value)


# Test 6: Bad date, empty payee, bad amount raise StatementError with line number
def test_bad_date():
    """A bad date raises StatementError whose message contains the line number."""
    text = "Date,Description,Amount\nnot-a-date,Coffee,-12.50\n"
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    with pytest.raises(StatementError) as exc_info:
        parse_csv(text, columns)
    assert "2" in str(exc_info.value)


def test_empty_payee():
    """An empty payee raises StatementError whose message contains the line number."""
    text = "Date,Description,Amount\n01/15/2024,, -12.50\n"
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    with pytest.raises(StatementError) as exc_info:
        parse_csv(text, columns)
    assert "2" in str(exc_info.value)


def test_bad_amount():
    """A bad amount raises StatementError whose message contains the line number."""
    text = "Date,Description,Amount\n01/15/2024,Coffee,abc\n"
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    with pytest.raises(StatementError) as exc_info:
        parse_csv(text, columns)
    assert "2" in str(exc_info.value)


# Test 7: Payee with quoted comma
def test_quoted_comma_payee():
    """A payee with a quoted comma ('Smith, J') is kept whole."""
    text = 'Date,Description,Amount\n01/15/2024,"Smith, J",-12.50\n'
    columns = CsvColumns(date="Date", payee="Description", amount="Amount")
    result = parse_csv(text, columns)

    assert len(result.rows) == 1
    assert result.rows[0].payee == "Smith, J"
    assert result.rows[0].amount_cents == -1250


@pytest.mark.parametrize(
    "body",
    ["01/02/2026,Shop\n", "01/02/2026,Shop,1.00,extra\n", '01/02/2026,"Shop\r,1.00\n'],
    ids=["short-row", "extra-field", "malformed"],
)
def test_malformed_rows_raise_statement_error(body: str) -> None:
    """Short, long or malformed rows are refused as statement errors, never other exceptions."""
    with pytest.raises(StatementError):
        parse_csv(
            "Date,Desc,Amount\n" + body, CsvColumns(date="Date", payee="Desc", amount="Amount")
        )


@pytest.mark.parametrize("text", ["(12.00", "12.00)", "($5"])
def test_unbalanced_parentheses_refused(text: str) -> None:
    """A parenthesis without its partner is not a negative amount."""
    with pytest.raises(StatementError):
        parse_amount(text)
