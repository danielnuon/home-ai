"""Tests for speech_chunks: cut a chat reply into pieces to speak."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.voice.chunks import MAX_CHUNK, speech_chunks
from aiplatform.voice.speech_text import paragraphs


@settings(max_examples=150)
@given(
    st.text(
        min_size=0,
        max_size=2000,
        alphabet=st.characters(
            whitelist_categories=("Lu", "Ll", "Nd", "Pc", "Pd", "Po", "Zs"),
        ),
    )
)
def test_hypothesis(text: str) -> None:
    """Every piece is non-blank and at most MAX_CHUNK long, and the pieces
    without any blank space equal the paragraphs text without any blank space.
    """
    pieces = speech_chunks(text)
    for piece in pieces:
        assert piece, "piece is non-blank"
        assert len(piece) <= MAX_CHUNK, f"piece too long: {len(piece)}"

    # Build the expected text: all paragraphs joined (no extra blank spaces)
    expected = "".join(paragraphs(text)).replace(" ", "")
    actual = "".join(pieces).replace(" ", "")
    assert actual == expected, (
        f"pieces text mismatch\nexpected: {expected[:100]}\nactual: {actual[:100]}"
    )


def test_simple_list() -> None:
    r"""'- one\\n- two' gives ('one', 'two')."""
    result = speech_chunks("- one\n- two")
    assert result == ("one", "two")


def test_simple_sentences() -> None:
    """'It costs 3.50 today. Fine.' gives one piece, unchanged."""
    result = speech_chunks("It costs 3.50 today. Fine.")
    assert result == ("It costs 3.50 today. Fine.",)


def test_empty() -> None:
    """'' gives ()."""
    result = speech_chunks("")
    assert result == ()


def test_lengths_x1000() -> None:
    """'x' * 1000 gives [400, 400, 200]."""
    text = "x" * 1000
    pieces = speech_chunks(text)
    lengths = [len(p) for p in pieces]
    assert lengths == [400, 400, 200]


def test_lengths_word200() -> None:
    """'word ' * 200 gives [399, 399, 199]."""
    text = "word " * 200
    pieces = speech_chunks(text)
    lengths = [len(p) for p in pieces]
    assert lengths == [399, 399, 199]


def test_lengths_comma99() -> None:
    """('a' * 99 + ', ') * 10 gives [302, 302, 302, 100]."""
    text = ("a" * 99 + ", ") * 10
    pieces = speech_chunks(text)
    lengths = [len(p) for p in pieces]
    assert lengths == [302, 302, 302, 100]


def test_lengths_hi_there() -> None:
    """'Hi there. ' * 100 gives [399, 399, 199]."""
    text = "Hi there. " * 100
    pieces = speech_chunks(text)
    lengths = [len(p) for p in pieces]
    assert lengths == [399, 399, 199]


def test_max_total_30_paragraphs() -> None:
    r"""30 paragraphs of 'y' * 300, joined by \\n\\n, give 21 pieces:
    20 of 300 characters and 'The rest is on screen.'.
    """
    paragraphs_text = "\n\n".join(["y" * 300] * 30)
    pieces = speech_chunks(paragraphs_text)
    assert len(pieces) == 21
    for i in range(20):
        assert len(pieces[i]) == 300
    assert pieces[20] == "The rest is on screen."


def test_max_total_20_paragraphs() -> None:
    """20 such paragraphs give 20 pieces and no closing sentence."""
    paragraphs_text = "\n\n".join(["y" * 300] * 20)
    pieces = speech_chunks(paragraphs_text)
    assert len(pieces) == 20
    for p in pieces:
        assert p != "The rest is on screen."


def test_no_words_lost() -> None:
    """No words are lost, for 'word0 word1 ... word299 ': the pieces joined by
    a space equal the text without its last space.
    """
    words = " ".join(f"word{i}" for i in range(300)) + " "
    pieces = speech_chunks(words)
    joined = " ".join(pieces)
    assert joined == words.rstrip()


def test_comma_at_boundary() -> None:
    """'a' * 200 + ',' + 'b' * 300 gives ('a'*200 + ',', 'b'*300)."""
    text = "a" * 200 + "," + "b" * 300
    pieces = speech_chunks(text)
    assert pieces == ("a" * 200 + ",", "b" * 300)
