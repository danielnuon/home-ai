"""Tests for pick and _sift_group title changes."""

import json

from aiplatform.chat_files.read import (
    Part,
    Source,
    pick,
    read_files,
)


class _AskRecorder:
    """A made-up ask that records its messages and answers JSON in the reader's form."""

    def __init__(self) -> None:
        self.messages: list[list[dict[str, str]]] = []
        self.responses: list[str] = []

    def __call__(self, messages: list[dict[str, str]]) -> str:
        self.messages.append(messages)
        if self.responses:
            return self.responses.pop(0)
        return "{}"


def _make_response(answer: str, points: list[dict]) -> str:
    """Return a JSON string in the reader's form."""
    return json.dumps(
        {
            "answer": answer,
            "points": points,
            "steering": False,
            "settled": False,
            "open": [],
        }
    )


class TestPick:
    """Tests for the pick function."""

    def test_pick_apple_pear_plum(self) -> None:
        """pick with 3 most: pages (1,1), (2,1), (2,3) in that order."""
        parts: list[Part] = [
            Part(file=1, page=1, text="zzz"),
            Part(file=1, page=2, text="apple pear"),
            Part(file=2, page=1, text="qqq"),
            Part(file=2, page=2, text="apple"),
            Part(file=2, page=3, text="apple pear plum"),
        ]
        result = pick(parts, "apple pear plum", 3)
        assert len(result) == 3
        assert result[0] == Part(file=1, page=1, text="zzz")
        assert result[1] == Part(file=2, page=1, text="qqq")
        assert result[2] == Part(file=2, page=3, text="apple pear plum")

    def test_pick_apple_pear_plum_4(self) -> None:
        """pick with 4 most: also (1,2) in its old place."""
        parts: list[Part] = [
            Part(file=1, page=1, text="zzz"),
            Part(file=1, page=2, text="apple pear"),
            Part(file=2, page=1, text="qqq"),
            Part(file=2, page=2, text="apple"),
            Part(file=2, page=3, text="apple pear plum"),
        ]
        result = pick(parts, "apple pear plum", 4)
        assert len(result) == 4
        assert result[0] == Part(file=1, page=1, text="zzz")
        assert result[1] == Part(file=1, page=2, text="apple pear")
        assert result[2] == Part(file=2, page=1, text="qqq")
        assert result[3] == Part(file=2, page=3, text="apple pear plum")

    def test_three_files_most_2(self) -> None:
        """Three files of two parts each and most 2: the first parts of files 1 and 2."""
        parts: list[Part] = [
            Part(file=1, page=1, text="first of 1"),
            Part(file=1, page=2, text="second of 1"),
            Part(file=2, page=1, text="first of 2"),
            Part(file=2, page=2, text="second of 2"),
            Part(file=3, page=1, text="first of 3"),
            Part(file=3, page=2, text="second of 3"),
        ]
        result = pick(parts, "something", 2)
        assert len(result) == 2
        assert result[0] == Part(file=1, page=1, text="first of 1")
        assert result[1] == Part(file=2, page=1, text="first of 2")

    def test_tax_does_not_match_taxi(self) -> None:
        """'tax' in the question doesn't count for a part that says 'taxi'.

        First part of each file has priority, so with most=1 the first part of file 1 is kept.
        """
        parts: list[Part] = [
            Part(file=1, page=1, text="taxi"),
            Part(file=2, page=1, text="tax"),
        ]
        result = pick(parts, "tax", 1)
        assert len(result) == 1
        assert result[0] == Part(file=1, page=1, text="taxi")

    def test_at_most_most_all(self) -> None:
        """At most most parts: all of them."""
        parts: list[Part] = [
            Part(file=1, page=1, text="a"),
            Part(file=1, page=2, text="b"),
        ]
        result = pick(parts, "q", 5)
        assert len(result) == 2
        assert result == parts


class TestSiftGroupTitles:
    """Tests for _sift_group title changes using Source.name."""

    def test_lease_pdf_titles(self) -> None:
        """lease.pdf of two pages: messages hold 'lease.pdf, page 1' and 'lease.pdf, page 2'."""
        recorder = _AskRecorder()
        recorder.responses.append(_make_response("answer", []))
        src = Source(name="lease.pdf", pages=("page1", "page2"))
        read_files(ask=recorder, question="q", files=(src,), groups=1)
        msgs = recorder.messages[0]
        # Messages are: system, then pages
        # Find the page titles in the messages
        page_titles = []
        for msg in msgs:
            if isinstance(msg.get("content"), str) and "lease.pdf, page" in msg["content"]:
                page_titles.append(msg["content"])
        # The pages are sent as part of the message content
        # Let's check the messages contain the right titles
        assert any("lease.pdf, page 1" in str(msg) for msg in msgs)
        assert any("lease.pdf, page 2" in str(msg) for msg in msgs)

    def test_two_files_second_page_title(self) -> None:
        """With a second file notes.txt, also 'notes.txt, page 1'."""
        recorder = _AskRecorder()
        recorder.responses.append(_make_response("answer", []))
        src1 = Source(name="lease.pdf", pages=("page1",))
        src2 = Source(name="notes.txt", pages=("page1",))
        read_files(ask=recorder, question="q", files=(src1, src2), groups=1)
        msgs = recorder.messages[0]
        assert any("notes.txt, page 1" in str(msg) for msg in msgs)
