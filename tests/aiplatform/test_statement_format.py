"""Tests for statement_format from finance_import_child."""

import pytest

from aiplatform.operations.finance_import_child import ImportRefusedError, statement_format


def test_statement_format_csv():
    """csv extension returns csv."""
    assert statement_format("a.csv") == "csv"


def test_statement_format_ofx():
    """ofx extension returns ofx."""
    assert statement_format("a.ofx") == "ofx"


def test_statement_format_qfx():
    """qfx extension returns qfx."""
    assert statement_format("a.qfx") == "qfx"


def test_statement_format_uppercase():
    """uppercase extension returns lowercase format."""
    assert statement_format("B.CSV") == "csv"


def test_statement_format_pdf():
    """pdf extension raises ImportRefusedError."""
    with pytest.raises(ImportRefusedError) as exc_info:
        statement_format("a.pdf")
    assert str(exc_info.value).startswith("Brain reads CSV, OFX or QFX exports")


def test_statement_format_no_extension():
    """no extension raises ImportRefusedError."""
    with pytest.raises(ImportRefusedError) as exc_info:
        statement_format("a")
    assert str(exc_info.value).startswith("Brain reads CSV, OFX or QFX exports")


def test_statement_format_double_extension():
    """double extension raises ImportRefusedError."""
    with pytest.raises(ImportRefusedError) as exc_info:
        statement_format("a.csv.txt")
    assert str(exc_info.value).startswith("Brain reads CSV, OFX or QFX exports")


def test_statement_format_empty():
    """empty string raises ImportRefusedError."""
    with pytest.raises(ImportRefusedError) as exc_info:
        statement_format("")
    assert str(exc_info.value).startswith("Rename the file")


def test_statement_format_dot_csv():
    """dot-csv raises ImportRefusedError."""
    with pytest.raises(ImportRefusedError) as exc_info:
        statement_format(".csv")
    assert str(exc_info.value).startswith("Rename the file")
