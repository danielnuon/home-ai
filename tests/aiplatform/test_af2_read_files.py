"""Tests for the file reader: parts_of, pick, and read_files."""

import json

from aiplatform.chat_files.read import (
    Part,
    Source,
    parts_of,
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


class TestPartsOf:
    """Tests for the parts_of function."""

    def test_splits_long_page(self) -> None:
        """Long page is split into multiple parts."""
        text = "a" * 2500
        src = Source(name="f", pages=(text,))
        parts = parts_of((src,))
        assert len(parts) == 2
        assert parts[0].file == 1
        assert parts[0].page == 1
        assert len(parts[0].text) <= 2000

    def test_no_blank_parts(self) -> None:
        """Blank-only pages produce no parts."""
        src = Source(name="f", pages=("   \n  \n  ",))
        parts = parts_of((src,))
        assert len(parts) == 0

    def test_multiple_files(self) -> None:
        """Parts from multiple files keep their file numbers."""
        src1 = Source(name="a", pages=("hello",))
        src2 = Source(name="b", pages=("world",))
        parts = parts_of((src1, src2))
        assert len(parts) == 2
        assert parts[0].file == 1
        assert parts[1].file == 2


class TestPick:
    """Tests for the pick function."""

    def test_all_when_under_most(self) -> None:
        """All parts returned when under the limit."""
        parts = [Part(1, 1, "x"), Part(2, 1, "y")]
        assert pick(parts, "question", 5) == parts

    def test_selects_by_shared_words(self) -> None:
        """Parts with more shared words are selected first."""
        parts = [
            Part(1, 1, "apple banana cherry"),
            Part(2, 1, "dog elephant fox"),
            Part(3, 1, "apple dog grape"),
        ]
        picked = pick(parts, "apple banana elephant", 2)
        assert len(picked) == 2
        assert picked[0] is parts[0]

    def test_sort_by_negative_shared_then_index(self) -> None:
        """Ties broken by earlier index."""
        parts = [
            Part(1, 1, "x y z"),
            Part(2, 1, "a b c d e"),
        ]
        picked = pick(parts, "a b c x y z", 1)
        assert len(picked) == 1
        assert picked[0] is parts[0]


class TestReadFiles:
    """Tests for the read_files function."""

    def test_two_calls_six_pages(self) -> None:
        """Six short pages: two calls, and a point with source 1 of the
        second call stands under page 6.
        """
        recorder = _AskRecorder()
        pages = tuple(f"page {i} content here" for i in range(1, 7))
        src = Source(name="doc", pages=pages)

        recorder.responses.append(
            _make_response("answer one", [{"text": "fact from page 1", "source": 1}])
        )
        recorder.responses.append(
            _make_response("answer two", [{"text": "fact from page 6", "source": 1}])
        )

        result = read_files(
            ask=recorder,
            question="test question",
            files=(src,),
            groups=2,
        )

        assert len(recorder.messages) == 2
        for msgs in recorder.messages:
            assert msgs[0]["role"] == "system"
            assert msgs[0]["content"].startswith("You read parts of files")

        assert len(result.facts) == 2
        assert result.facts[0].file == 1
        assert result.facts[0].page == 1
        assert result.facts[1].file == 1
        assert result.facts[1].page == 6

    def test_system_message_is_system(self) -> None:
        """The system message is SYSTEM."""
        recorder = _AskRecorder()
        from aiplatform.chat_files.read import SYSTEM

        recorder.responses.append(_make_response("answer", []))
        src = Source(name="f", pages=("short",))
        read_files(ask=recorder, question="q", files=(src,), groups=1)
        msgs = recorder.messages[0]
        assert msgs[0] == {"role": "system", "content": SYSTEM}

    def test_word_not_in_ask_not_in_repr(self) -> None:
        """A word of a file that ask doesn't repeat isn't in repr of the result."""
        recorder = _AskRecorder()
        recorder.responses.append(_make_response("answer", []))
        src = Source(name="f", pages=("secret word here",))
        result = read_files(ask=recorder, question="q", files=(src,), groups=1)
        assert "secret" not in repr(result)

    def test_ask_raises_unread(self) -> None:
        """Ask that always raises: unread is True."""

        def ask_raises(messages: list[dict[str, str]]) -> str:
            raise RuntimeError("no model")

        recorder = _AskRecorder()
        recorder.responses.append(_make_response("answer", []))
        src = Source(name="f", pages=("page",))
        result = read_files(ask=ask_raises, question="q", files=(src,), groups=1)
        assert result.unread is True
        assert len(result.facts) == 0

    def test_no_files(self) -> None:
        """No files: the same, and no call."""
        recorder = _AskRecorder()
        result = read_files(ask=recorder, question="q", files=(), groups=1)
        assert result.unread is True
        assert result.whole is False
        assert len(recorder.messages) == 0
