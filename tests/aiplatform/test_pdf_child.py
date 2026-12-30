"""The text of a PDF comes from a bounded child process, and a bad file is only ever refused."""

import io
import json
import subprocess
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter

from aiplatform.chat_files import pdf_child
from aiplatform.chat_files.pdf_child import PdfError, pages_of, read_pdf


def made(*pages: str) -> bytes:
    """A small PDF with one line of text on each page."""
    bodies = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]  # fmt: skip
    kids = []
    for text in pages:
        words = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode()
        bodies.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(words), words))
        bodies.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >> >> >>" % len(bodies)
        )
        kids.append(b"%d 0 R" % len(bodies))
    bodies[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out, places = b"%PDF-1.4\n", []
    for number, body in enumerate(bodies, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    size = len(bodies) + 1
    return b"%s\nxref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (
        out, size, table, size, len(out) + 1)  # fmt: skip


def locked(password: str) -> bytes:
    """The same with a password to open it; an empty one only forbids changes."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(made("a kept word"))))
    writer.encrypt(user_password=password, owner_password="made-up", algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_the_pages_come_back_in_order_from_the_child() -> None:
    """A page without text keeps its place, so page numbers stay right."""
    pages, cut = read_pdf(made("first words", "", "third words"))
    assert [page.strip() for page in pages] == ["first words", "", "third words"]
    assert not cut


def test_passwords() -> None:
    """One that is needed is named as the reason; one that isn't doesn't matter."""
    with pytest.raises(PdfError) as refusal:
        read_pdf(locked("made-up"))
    assert refusal.value.code == "password"
    assert read_pdf(locked(""))[0][0].strip() == "a kept word"


@pytest.mark.parametrize("data", [b"", b"%PDF-1.4", b"%PDF-1.4\n" + b"\x00\xff" * 500, b"hello"])
def test_a_broken_file_is_unreadable(data: bytes) -> None:
    """Whatever the parser raises, one code comes out."""
    with pytest.raises(PdfError) as refusal:
        read_pdf(data)
    assert refusal.value.code == "unreadable"


def test_the_most_pages_and_characters(monkeypatch: pytest.MonkeyPatch) -> None:
    """What is past either limit is left out, and said so; exactly at the limit nothing is."""
    data = made("aaaa", "bbbb", "cccc")
    monkeypatch.setattr(pdf_child, "MAX_PAGES", 2)
    assert (len(pages_of(data)[0]), pages_of(data)[1]) == (2, True)
    monkeypatch.setattr(pdf_child, "MAX_PAGES", 3)
    whole, cut = pages_of(data)
    assert (len(whole), cut) == (3, False)
    size = sum(map(len, whole))
    monkeypatch.setattr(pdf_child, "MAX_CHARS", size)
    assert pages_of(data) == (whole, False)
    monkeypatch.setattr(pdf_child, "MAX_CHARS", size - 1)
    pages, cut = pages_of(data)
    assert (sum(map(len, pages)), cut) == (size - 1, True)
    monkeypatch.setattr(pdf_child, "MAX_CHARS", len(whole[0]))
    assert pages_of(data) == (whole[:1], True)


def _child(monkeypatch: pytest.MonkeyPatch, stdout: bytes, code: int = 0) -> list[dict[str, Any]]:
    """Stand in for the child; the list gets how it was started."""
    calls: list[dict[str, Any]] = []

    def run(args: list[str], **options: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append({"args": args} | options)
        return subprocess.CompletedProcess(args, code, stdout)

    monkeypatch.setattr(pdf_child.subprocess, "run", run)
    return calls


@pytest.mark.parametrize(
    ("stdout", "code"),
    [
        (b"", 0),
        (b"not json", 0),
        (b"[]", 0),
        (b"{}", 0),
        (b'{"pages": ["a"], "cut": false}', 1),
        (b'{"pages": ["a"], "cut": false, "more": 1}', 0),
        (b'{"error": "words from the file"}', 0),
    ],
)
def test_only_the_two_forms_are_taken(
    monkeypatch: pytest.MonkeyPatch, stdout: bytes, code: int
) -> None:
    """A child that died or answered something else gave no text."""
    _child(monkeypatch, stdout, code)
    with pytest.raises(PdfError) as refusal:
        read_pdf(b"x")
    assert refusal.value.code == "unreadable"


def test_half_a_character_can_be_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    """The parser can give a lone surrogate, which no database takes."""
    _child(monkeypatch, json.dumps({"pages": ["a\ud800b"], "cut": False}).encode())
    assert read_pdf(b"x") == (("a?b",), False)


def test_the_child_gets_nothing_but_the_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    """No environment, no file name, isolated from the folder it starts in, and a time limit."""
    calls = _child(monkeypatch, b'{"pages": [], "cut": false}')
    read_pdf(b"the bytes")
    (call,) = calls
    assert call["input"] == b"the bytes"
    assert call["env"] == {}
    assert call["timeout"] == pdf_child.CHILD_SECONDS
    assert call["stderr"] is subprocess.DEVNULL
    assert "-I" in call["args"]


def test_a_child_that_takes_too_long(monkeypatch: pytest.MonkeyPatch) -> None:
    """It is ended, and the file is unreadable."""
    monkeypatch.setattr(pdf_child, "CHILD_SECONDS", 0.001)
    with pytest.raises(PdfError) as refusal:
        read_pdf(made("words"))
    assert refusal.value.code == "unreadable"
