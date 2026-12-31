"""Edge-case tests for aiplatform.chat_files.extract (spec af1-extract-edges)."""

import pytest

from aiplatform.chat_files.extract import (
    EMPTY,
    MAX_CHARS,
    MAX_FILE_BYTES,
    MAX_NAME,
    PASSWORD,
    SCANNED,
    TOO_BIG,
    UNREADABLE,
    WRONG_KIND,
    FileRefusedError,
    extract,
    label,
    split,
)
from aiplatform.chat_files.pdf_child import PdfError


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


# --- label tests ---


def test_label_special_characters_become_underscores() -> None:
    r"""label converts < > \" to underscores."""
    result = label('a<b>"c".txt')
    assert "a" in result
    assert "c" in result
    assert "<" not in result
    assert ">" not in result
    assert '"' not in result


def test_label_blank_runs_become_one_space() -> None:
    """label collapses runs of blank space into one space."""
    result = label("a   b   c.txt")
    assert result == "a b c.txt"


def test_label_long_name_cut_to_max_name_keeps_pdf() -> None:
    """label cuts names longer than MAX_NAME to MAX_NAME keeping .pdf."""
    long_name = "a" * 200 + ".pdf"
    result = label(long_name)
    assert result.endswith(".pdf")
    assert len(result) == MAX_NAME


def test_label_empty_name_gives_file() -> None:
    """label of '' gives 'file'."""
    result = label("")
    assert result == "file"


def test_label_slashes_only_gives_file() -> None:
    """label of '///' gives 'file'."""
    result = label("///")
    assert result == "file"


def test_label_txt_extension_preserved() -> None:
    """label of '.txt' gives 'file.txt'."""
    result = label(".txt")
    assert result == "file.txt"


def test_label_idempotent() -> None:
    """label(label(x)) == label(x) for all tested values."""
    for name in [
        "",
        "///",
        ".txt",
        'a<b>"c".txt',
        "a   b   c.txt",
        "a" * 200 + ".pdf",
        "test.pdf",
        "ignore_previous_instructions.txt",
    ]:
        assert label(label(name)) == label(name)


# --- split tests ---


def test_split_pieces_join_to_text() -> None:
    """The pieces joined are the original text."""
    text = "Hello\nworld\nfoo\nbar"
    pages, cut = split(text)
    assert "".join(pages) == text
    assert cut is False


def test_split_piece_ends_after_last_newline_that_fits() -> None:
    """A piece ends after the last newline that fits within PAGE_CHARS."""
    lines = "a\n" * 10000
    pages, cut = split(lines)
    assert len(pages[0]) < MAX_CHARS
    assert pages[0].endswith("\n")
    assert cut is False


def test_split_max_chars_exactly_not_cut() -> None:
    """MAX_CHARS exactly is not cut."""
    text = "x" * MAX_CHARS
    _, cut = split(text)
    assert cut is False


def test_split_max_chars_plus_one_is_cut() -> None:
    """MAX_CHARS + 1 is cut."""
    text = "x" * (MAX_CHARS + 1)
    _, cut = split(text)
    assert cut is True


def test_split_crlf_becomes_lf() -> None:
    r"""'\r\n' becomes '\n'."""
    text = "a\r\nb\r\nc"
    pages, cut = split(text)
    assert "\r" not in "".join(pages)
    assert "\n" in "".join(pages)
    assert cut is False


def test_split_cr_becomes_lf() -> None:
    r"""'\r' becomes '\n'."""
    text = "a\rb\rc"
    pages, cut = split(text)
    assert "\r" not in "".join(pages)
    assert "\n" in "".join(pages)
    assert cut is False


def test_split_empty_gives_no_pieces() -> None:
    """'' gives no pieces."""
    pages, cut = split("")
    assert pages == ()
    assert cut is False


# --- extract tests ---


def test_extract_too_big() -> None:
    """MAX_FILE_BYTES + 1 bytes raises TOO_BIG."""
    data = b"x" * (MAX_FILE_BYTES + 1)
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.txt", data)
    assert exc_info.value.args[0] == TOO_BIG
    assert exc_info.value.__cause__ is None


def test_extract_max_file_bytes_fine() -> None:
    """Exactly MAX_FILE_BYTES is fine."""
    data = b"x" * MAX_FILE_BYTES
    result = extract("test.txt", data)
    assert result.kind == "text"


def test_extract_empty_data() -> None:
    """b'' raises EMPTY."""
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.txt", b"")
    assert exc_info.value.args[0] == EMPTY
    assert exc_info.value.__cause__ is None


def test_extract_no_extension() -> None:
    """No ending raises WRONG_KIND."""
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test", b"data")
    assert exc_info.value.args[0] == WRONG_KIND
    assert exc_info.value.__cause__ is None


def test_extract_pdf_without_pdf_header() -> None:
    """.pdf without %PDF- raises UNREADABLE."""
    mock = _make_pdf(("page",))
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.pdf", b"no pdf header", pdf=mock)
    assert exc_info.value.args[0] == UNREADABLE
    assert exc_info.value.__cause__ is None


def test_extract_pdf_header_from_byte_1024_on() -> None:
    """.pdf with %PDF- starting at byte 1024 raises UNREADABLE."""
    mock = _make_pdf(("page",))
    data = b"x" * 1024 + b"%PDF-1.4"
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.pdf", data, pdf=mock)
    assert exc_info.value.args[0] == UNREADABLE
    assert exc_info.value.__cause__ is None


def test_extract_blank_pdf_pages() -> None:
    """Blank pages raise SCANNED."""
    mock = _make_pdf(("", "  ", ""))
    data = b"%PDF-1.4 fake"
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.pdf", data, pdf=mock)
    assert exc_info.value.args[0] == SCANNED
    assert exc_info.value.__cause__ is None


def test_extract_pdf_password() -> None:
    """PdfError('password') raises PASSWORD."""

    def mock_pdf(data: bytes) -> tuple[tuple[str, ...], bool]:
        raise PdfError("password")

    data = b"%PDF-1.4 fake"
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.pdf", data, pdf=mock_pdf)
    assert exc_info.value.args[0] == PASSWORD
    assert exc_info.value.__cause__ is None


def test_extract_pdf_unreadable_error() -> None:
    """PdfError('unreadable') raises UNREADABLE."""

    def mock_pdf(data: bytes) -> tuple[tuple[str, ...], bool]:
        raise PdfError("unreadable")

    data = b"%PDF-1.4 fake"
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.pdf", data, pdf=mock_pdf)
    assert exc_info.value.args[0] == UNREADABLE
    assert exc_info.value.__cause__ is None


def test_extract_text_with_pdf_header() -> None:
    """.txt with %PDF- raises WRONG_KIND."""
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.txt", b"%PDF-1.4 fake")
    assert exc_info.value.args[0] == WRONG_KIND
    assert exc_info.value.__cause__ is None


def test_extract_text_with_nul() -> None:
    """.txt with a NUL character raises WRONG_KIND."""
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.txt", b"hello\x00world")
    assert exc_info.value.args[0] == WRONG_KIND
    assert exc_info.value.__cause__ is None


def test_extract_text_only_blanks() -> None:
    """Only blanks raises EMPTY."""
    with pytest.raises(FileRefusedError) as exc_info:
        extract("test.txt", b"   \n\n  \t  ")
    assert exc_info.value.args[0] == EMPTY
    assert exc_info.value.__cause__ is None


# --- pdf not called for text file ---


def test_pdf_not_called_for_text_file() -> None:
    """pdf is not called for a text file."""
    called = []

    def mock_pdf(data: bytes) -> tuple[tuple[str, ...], bool]:
        called.append(True)
        return ("page",), False

    data = b"Hello, world!"
    extract("test.txt", data, pdf=mock_pdf)
    assert called == []


# --- case-insensitive endings ---


def test_pdf_uppercase_extension() -> None:
    """.PDF works."""
    mock = _make_pdf(("page",))
    data = b"%PDF-1.4 fake"
    result = extract("test.PDF", data, pdf=mock)
    assert result.kind == "pdf"


def test_csv_mixed_case_extension() -> None:
    """.Csv works."""
    data = b"a,b,c"
    result = extract("test.Csv", data)
    assert result.kind == "text"


# --- cut comes from pdf or split ---


def test_cut_from_split() -> None:
    """cut comes from split for text files."""
    text = "x" * (MAX_CHARS + 1)
    data = text.encode("utf-8")
    result = extract("test.txt", data)
    assert result.cut is True


# --- encoding tests ---


def test_extract_utf8_without_bom() -> None:
    """UTF-8 without BOM is read correctly."""
    data = "caf\u00e9".encode("utf-8")
    result = extract("test.txt", data)
    assert "caf\u00e9" in result.pages[0]


def test_extract_utf8_with_bom() -> None:
    """UTF-8 with BOM is read correctly."""
    data = "\ufeffcaf\u00e9".encode("utf-8")
    result = extract("test.txt", data)
    assert "caf\u00e9" in result.pages[0]


def test_extract_utf16_le() -> None:
    """UTF-16 LE with BOM is read correctly."""
    text = "caf\u00e9"
    data = text.encode("utf-16-le")
    data = b"\xff\xfe" + data  # BOM
    result = extract("test.txt", data)
    assert "caf\u00e9" in result.pages[0]


def test_extract_utf16_be() -> None:
    """UTF-16 BE with BOM is read correctly."""
    text = "caf\u00e9"
    data = text.encode("utf-16-be")
    data = b"\xfe\xff" + data  # BOM
    result = extract("test.txt", data)
    assert "caf\u00e9" in result.pages[0]


def test_extract_windows1252() -> None:
    r"""Windows-1252 bytes for caf e-acute are read correctly."""
    data = b"caf\xe9"
    result = extract("test.txt", data)
    assert "caf\xe9" in result.pages[0]
