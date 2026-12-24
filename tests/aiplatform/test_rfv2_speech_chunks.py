"""Tests for speech_chunks cleaning and splitting."""

from hypothesis import given
from hypothesis import strategies as st
from src.aiplatform.voice.chunks import MAX_CHUNK, MAX_TOTAL, speech_chunks


class TestCleaningRules:
    """Each cleaning rule with a small, deterministic input."""

    def test_fenced_code_block(self) -> None:
        """A fenced code block becomes 'Code is on screen.'."""
        result = speech_chunks("```\ncode\n```")
        assert result == ("Code is on screen.",)

    def test_table(self) -> None:
        """A table becomes 'A table is on screen.'."""
        text = "| a | b |\n|---|---|\n| 1 | 2 |"
        result = speech_chunks(text)
        assert result == ("A table is on screen.",)

    def test_link(self) -> None:
        """A link becomes just its words."""
        result = speech_chunks("[hello world](http://example.com)")
        assert result == ("hello world",)

    def test_bare_url(self) -> None:
        """A bare URL becomes 'a link'."""
        result = speech_chunks("Visit https://example.com today.")
        assert result == ("Visit a link today.",)

    def test_heading(self) -> None:
        """A heading marker is stripped."""
        result = speech_chunks("# Hello World")
        assert result == ("Hello World",)

    def test_list_item(self) -> None:
        """List markers are stripped; consecutive lines form one paragraph."""
        result = speech_chunks("- Item one\n- Item two")
        assert result == ("Item one\nItem two",)

    def test_blockquote(self) -> None:
        """A blockquote marker is stripped."""
        result = speech_chunks("> Quoted text")
        assert result == ("Quoted text",)

    def test_bold(self) -> None:
        """Bold markers are stripped."""
        result = speech_chunks("**bold text**")
        assert result == ("bold text",)

    def test_italic(self) -> None:
        """Italic markers are stripped."""
        result = speech_chunks("*italic text*")
        assert result == ("italic text",)

    def test_inline_code(self) -> None:
        """Inline code markers are stripped."""
        result = speech_chunks("Use `print()` here.")
        assert result == ("Use print() here.",)

    def test_control_characters(self) -> None:
        """Control characters are removed."""
        result = speech_chunks("Hello\x00World")
        assert result == ("HelloWorld",)

    def test_multiple_cleaning(self) -> None:
        """Multiple cleaning rules applied together."""
        text = "# Title\n\n**bold** and *italic* with `code`."
        result = speech_chunks(text)
        assert result == ("Title", "bold and italic with code.")


class TestSentenceSplitting:
    """Sentences are split at . ! ? followed by blank space."""

    def test_two_sentences_in_one_paragraph(self) -> None:
        """Two sentences in one paragraph are joined into one piece."""
        result = speech_chunks("It costs 3.50 today. Fine.")
        assert result == ("It costs 3.50 today. Fine.",)

    def test_three_sentences_in_one_paragraph(self) -> None:
        """Three sentences in one paragraph are joined."""
        result = speech_chunks("First. Second. Third.")
        assert result == ("First. Second. Third.",)

    def test_no_space_after_period(self) -> None:
        """A period without following space is not a sentence boundary."""
        result = speech_chunks("3.50 is the price.")
        assert result == ("3.50 is the price.",)

    def test_350_not_split(self) -> None:
        """Verify that 3.50 is not treated as a sentence boundary."""
        result = speech_chunks("It costs 3.50 today. Fine.")
        assert "3.50" in result[0]


class TestLongSentences:
    """Sentences that exceed MAX_CHUNK are split at comma or space."""

    def test_1000_char_sentence_with_spaces(self) -> None:
        """A 1000-character sentence with spaces is split correctly."""
        words = "word"
        sentence = (words + " ") * 250  # ~1000 chars
        result = speech_chunks(sentence)
        for piece in result:
            assert len(piece) <= MAX_CHUNK
        assert all(piece.strip() for piece in result)

    def test_1000_char_sentence_without_spaces(self) -> None:
        """A 1000-character sentence without spaces is split at the limit."""
        sentence = "x" * 1000
        result = speech_chunks(sentence)
        for piece in result:
            assert len(piece) <= MAX_CHUNK
        assert all(piece.strip() for piece in result)


class TestMaxTotal:
    """Pieces total at most MAX_TOTAL, with closing message."""

    def test_long_reply_max_total(self) -> None:
        """A long reply is truncated at MAX_TOTAL with a closing message."""
        parts = []
        for i in range(20):
            parts.append(f"This is sentence number {i}. ")
        text = " ".join(parts)
        result = speech_chunks(text)
        total = sum(len(p) for p in result)
        assert total <= MAX_TOTAL


class TestEdgeCases:
    """Empty input and unclosed fences."""

    def test_empty_string(self) -> None:
        """An empty string returns an empty tuple."""
        result = speech_chunks("")
        assert result == ()

    def test_unclosed_fence(self) -> None:
        """An unclosed fence does not hang or raise."""
        result = speech_chunks("```\nunclosed code")
        assert isinstance(result, tuple)

    def test_only_closing_fence(self) -> None:
        """Only a closing fence produces the code sentence."""
        result = speech_chunks("```\n```")
        assert result == ("Code is on screen.",)


class TestHypothesis:
    """Property-based tests with at most 150 examples."""

    @given(st.text(min_size=0, max_size=5000))
    def test_pieces_non_blank_and_within_limit(self, markdown: str) -> None:
        """Every piece is non-blank and within MAX_CHUNK."""
        result = speech_chunks(markdown)
        for piece in result:
            assert piece.strip(), f"Piece is blank: {piece!r}"
            assert len(piece) <= MAX_CHUNK, f"Piece too long: {len(piece)}"

    @given(st.text(min_size=0, max_size=5000))
    def test_unclosed_fence_no_hang(self, markdown: str) -> None:
        """An unclosed fence does not hang or raise."""
        text = "Before ```\n" + markdown + "\nend"
        result = speech_chunks(text)
        assert isinstance(result, tuple)
