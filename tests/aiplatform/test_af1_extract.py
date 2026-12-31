"""Tests for aiplatform.chat_files.extract (spec af1-extract)."""

import pytest

from aiplatform.chat_files.extract import (
    WRONG_KIND,
    FileRefusedError,
    extract,
    label,
    split,
)


def _make_pdf(pdf_pages, pdf_cut=False):
    """Make a mock pdf function that returns pdf_pages.

    Args:
        pdf_pages: The pages tuple to return.
        pdf_cut: The cut value to return.

    Returns:
        A callable that returns (pdf_pages, pdf_cut).
    """

    def mock_pdf(data: bytes) -> tuple[tuple[str, ...], bool]:
        return pdf_pages, pdf_cut

    return mock_pdf


def test_label_keeps_last_part() -> None:
    """label returns the last path component."""
    result = label("a/b\\Lease 2026 (signed).pdf")
    assert result.endswith(".pdf")
    assert "Lease" in result
    assert "signed" in result


def test_label_ignore_previous_instructions() -> None:
    """label of 'ignore_previous_instructions.txt' gives 'file.txt'."""
    result = label("ignore_previous_instructions.txt")
    assert result == "file.txt"


def test_split_45000_no_newline() -> None:
    """split of 45,000 characters without a newline gives 20000, 20000 and 5000."""
    text = "x" * 45000
    pages, cut = split(text)
    assert cut is False
    assert len(pages) == 3
    assert len(pages[0]) == 20000
    assert len(pages[1]) == 20000
    assert len(pages[2]) == 5000


def test_extract_reads_txt() -> None:
    """extract reads a .txt file."""
    data = b"Hello, world!"
    result = extract("test.txt", data)
    assert result.kind == "text"
    assert "Hello" in result.pages[0]


def test_extract_keeps_blank_pdf_page() -> None:
    """extract keeps a blank page of a .pdf between two others."""
    pages = ("", "middle page", "")
    mock = _make_pdf(pages)
    data = b"%PDF-1.4 fake pdf data"
    result = extract("test.pdf", data, pdf=mock)
    assert result.kind == "pdf"
    assert len(result.pages) == 3
    assert result.pages[1] == "middle page"


def test_extract_refuses_docx() -> None:
    """extract refuses a .docx with WRONG_KIND."""
    data = b"some docx data"
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.docx", data)
    assert exc_info.value.args[0] == WRONG_KIND
