"""Tests for three faults in extract.py (spec af1-f1)."""

import pytest
from hypothesis import given, settings
from hypothesis.strategies import composite, integers, lists, sampled_from

from aiplatform.chat_files.extract import (
    PAGE_CHARS,
    UNREADABLE,
    WRONG_KIND,
    FileRefusedError,
    extract,
    split,
)


def test_split_ends_with_newline() -> None:
    r"""split('ab\n' * 8000): first piece ends with \n, joined equals original."""
    text = "ab\n" * 8000
    pages, _cut = split(text)
    assert len(pages) == 2
    assert pages[0].endswith("\n")
    assert "".join(pages) == text


def test_split_no_piece_exceeds_page_chars() -> None:
    r"""split('\n' + 'a' * 25000): joined is the text, no piece > PAGE_CHARS."""
    text = "\n" + "a" * 25000
    pages, _cut = split(text)
    assert "".join(pages) == text
    for p in pages:
        assert len(p) <= PAGE_CHARS


@composite
def letter_and_length(draw):
    """A letter repeated 0-9000 times."""
    letter = draw(sampled_from("abcdefghijklmnopqrstuvwxyz"))
    length = draw(integers(min_value=0, max_value=9000))
    return letter, length


@given(
    lists(letter_and_length(), min_size=1, max_size=20),
)
@settings(max_examples=100, deadline=None)
def test_split_hypothesis(lines: list[tuple[str, int]]) -> None:
    """For at most 20 lines, each a letter times 0-9000, pieces round-trip."""
    joined_lines = [letter * num for letter, num in lines]
    text = "\n".join(joined_lines)
    pages, _cut = split(text)
    assert "".join(pages) == text
    for p in pages:
        assert len(p) > 0
        assert len(p) <= PAGE_CHARS


def test_pdf_with_pdf_marker_in_first_1024() -> None:
    r"""b'junk\n%PDF-1.4' as a.pdf is read; as a.txt raises WRONG_KIND."""
    data = b"junk\n%PDF-1.4"

    def mock_pdf(_data: bytes) -> tuple[tuple[str, ...], bool]:
        return (("page1",), False)

    result = extract("a.pdf", data, pdf=mock_pdf)
    assert result.kind == "pdf"

    with pytest.raises(FileRefusedError) as exc_info:
        extract("a.txt", data)
    assert exc_info.value.args[0] == WRONG_KIND


def test_pdf_marker_at_boundary() -> None:
    r"""b'x' * 1019 + b'%PDF-' is found; with 1020 it is UNREADABLE."""
    data_in = b"x" * 1019 + b"%PDF-"
    data_out = b"x" * 1020 + b"%PDF-"

    def mock_pdf(_data: bytes) -> tuple[tuple[str, ...], bool]:
        return (("page1",), False)

    result = extract("a.pdf", data_in, pdf=mock_pdf)
    assert result.kind == "pdf"

    with pytest.raises(FileRefusedError) as exc_info:
        extract("a.pdf", data_out, pdf=mock_pdf)
    assert exc_info.value.args[0] == UNREADABLE


def test_pdf_cut_value_true() -> None:
    """pdf returning (('hi',), True) gives cut=True."""

    def mock_pdf(_data: bytes) -> tuple[tuple[str, ...], bool]:
        return (("hi",), True)

    result = extract("a.pdf", b"%PDF-1.4 fake", pdf=mock_pdf)
    assert result.cut is True


def test_pdf_cut_value_false() -> None:
    """pdf returning (('hi',), False) gives cut=False."""

    def mock_pdf(_data: bytes) -> tuple[tuple[str, ...], bool]:
        return (("hi",), False)

    result = extract("a.pdf", b"%PDF-1.4 fake", pdf=mock_pdf)
    assert result.cut is False
