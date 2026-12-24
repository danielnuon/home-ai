"""Only a plain, short WAV recording passes; anything else is refused with a sentence."""

import io
import struct
import wave

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.voice import audio
from aiplatform.voice.audio import AudioRefused, check_wav


def chunk(name: bytes, content: bytes) -> bytes:
    """One chunk, padded to even length."""
    return name + struct.pack("<I", len(content)) + content + b"\0" * (len(content) % 2)


def riff(*chunks: bytes) -> bytes:
    """A RIFF file of these chunks with the right size."""
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def fmt(**changed: int) -> bytes:
    """A format chunk for 16 kHz mono with some fields changed."""
    fields = {"tag": 1, "channels": 1, "rate": 16_000, "byte_rate": 32_000, "align": 2, "bits": 16}
    return chunk(b"fmt ", struct.pack("<HHIIHH", *(fields | changed).values()))


SOUND = chunk(b"data", b"\0" * 3_200)
GOOD = riff(fmt(), SOUND)


@pytest.mark.parametrize(("rate", "channels"), [(16_000, 1), (48_000, 2), (8_000, 1)])
def test_files_from_the_standard_library(rate: int, channels: int) -> None:
    """One second written by ``wave`` is one second."""
    out = io.BytesIO()
    with wave.open(out, "wb") as made:
        made.setnchannels(channels)
        made.setsampwidth(2)
        made.setframerate(rate)
        made.writeframes(b"\0" * rate * channels * 2)
    assert check_wav(out.getvalue()) == 1.0


def test_unknown_chunks_are_skipped() -> None:
    """An odd-length chunk before, between and after the known ones changes nothing."""
    extra = chunk(b"LIST", b"abc")
    assert check_wav(riff(extra, fmt(), extra, SOUND, extra)) == 0.1


def test_longer_format_chunk() -> None:
    """The 18-byte format chunk that some writers make is accepted."""
    longer = chunk(b"fmt ", struct.pack("<HHIIHHH", 1, 1, 16_000, 32_000, 2, 16, 0))
    assert check_wav(riff(longer, SOUND)) == 0.1


def test_limits_are_inclusive() -> None:
    """Exactly 120 seconds and exactly 64 chunks pass; one more of either does not."""
    slow = fmt(rate=8_000, byte_rate=16_000)
    assert check_wav(riff(slow, chunk(b"data", b"\0" * 1_920_000))) == audio.MAX_SECONDS
    with pytest.raises(AudioRefused, match="too long"):
        check_wav(riff(slow, chunk(b"data", b"\0" * 1_920_002)))
    assert check_wav(riff(fmt(), SOUND, *[chunk(b"LIST", b"")] * 62)) == 0.1
    with pytest.raises(AudioRefused, match="too many"):
        check_wav(riff(fmt(), SOUND, *[chunk(b"LIST", b"")] * 63))


def test_shortest_recording() -> None:
    """One frame is enough."""
    assert check_wav(riff(fmt(), chunk(b"data", b"\0\0"))) == 1 / 16_000


def test_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file of exactly the limit passes, one byte over it does not."""
    assert audio.MAX_BYTES == 12_000_000
    monkeypatch.setattr(audio, "MAX_BYTES", len(GOOD))
    assert check_wav(GOOD) == 0.1
    monkeypatch.setattr(audio, "MAX_BYTES", len(GOOD) - 1)
    with pytest.raises(AudioRefused, match="too large"):
        check_wav(GOOD)


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "empty"),
        (b"RIFF\x04\0\0\0WAV", "not a WAV"),
        (b"RIFX" + GOOD[4:], "not a WAV"),
        (GOOD[:8] + b"WAVX" + GOOD[12:], "not a WAV"),
        (GOOD + b"\0", "size"),
        (GOOD[:-2], "size"),
        (riff(fmt(), SOUND, b"LIST"), "cut off"),
        (riff(fmt(), b"data" + struct.pack("<I", 3_202) + b"\0" * 3_200), "cut off"),
        (riff(fmt(), SOUND, b"LIST" + struct.pack("<I", 1) + b"a"), "cut off"),
        (riff(), "one format part"),
        (riff(fmt()), "one format part"),
        (riff(SOUND), "one format part"),
        (riff(SOUND, fmt()), "one format part"),
        (riff(fmt(), fmt(), SOUND), "one format part"),
        (riff(fmt(), SOUND, SOUND), "one format part"),
        (riff(chunk(b"fmt ", b"\1\0"), SOUND), "format is cut off"),
        (riff(fmt(tag=3), SOUND), "16-bit PCM"),
        (riff(fmt(tag=0xFFFE), SOUND), "16-bit PCM"),
        (riff(fmt(bits=8), SOUND), "16-bit PCM"),
        (riff(fmt(channels=0, align=0, byte_rate=0), SOUND), "mono or stereo"),
        (riff(fmt(channels=3, align=6, byte_rate=96_000), SOUND), "mono or stereo"),
        (riff(fmt(rate=7_999, byte_rate=15_998), SOUND), "sample rate"),
        (riff(fmt(rate=48_001, byte_rate=96_002), SOUND), "sample rate"),
        (riff(fmt(align=4), SOUND), "add up"),
        (riff(fmt(byte_rate=32_001), SOUND), "add up"),
        (riff(fmt(), chunk(b"data", b"\0" * 3)), "inside a sample"),
        (riff(fmt(), chunk(b"data", b"")), "no sound"),
    ],
)
def test_refusals(data: bytes, words: str) -> None:
    """Each fault has its own plain sentence."""
    with pytest.raises(AudioRefused, match=words):
        check_wav(data)


def outcome(data: bytes) -> None:
    """Either a length within the limits or a refusal; any other error fails the test."""
    try:
        length = check_wav(data)
    except AudioRefused:
        return
    assert 0 < length <= audio.MAX_SECONDS


@settings(max_examples=100)
@given(st.binary(max_size=200))
def test_any_bytes(data: bytes) -> None:
    """Random bytes, bare and behind a valid file mark, never cause another error."""
    outcome(data)
    outcome(riff(data))


@settings(max_examples=200)
@given(st.integers(0, 60), st.integers(0, 255))
def test_one_changed_byte(at: int, value: int) -> None:
    """A good file with one byte of its header changed never causes another error."""
    outcome(GOOD[:at] + bytes([value]) + GOOD[at + 1 :])
