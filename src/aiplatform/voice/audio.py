"""Check a WAV recording before anything reads it.

The chunks are read by hand with ``struct``, never with a decoder, and only the plain kind Brain's
page records is accepted: 16-bit PCM, mono or stereo, with nothing before or after it.
"""

import struct

MAX_BYTES = 12_000_000
"""The largest recording, header included."""
MAX_SECONDS = 120.0
"""The longest recording."""
MAX_CHUNKS = 64
"""The most chunks a file may hold."""
MIN_RATE, MAX_RATE = 8_000, 48_000
_FMT = struct.Struct("<HHIIHH")
_CHUNK = struct.Struct("<4sI")


class AudioRefused(ValueError):
    """The recording is not one Brain accepts; the message is a short plain sentence."""


def _chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    """Every chunk's id and content, in order.

    Args:
        data: The whole file.

    Returns:
        The chunks after the ``WAVE`` mark.

    Raises:
        AudioRefused: The file is empty, too large, not a WAV file, or a chunk runs past its end.
    """
    if not data or len(data) > MAX_BYTES:
        raise AudioRefused("The recording is empty or too large.")
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioRefused("The recording is not a WAV file.")
    if int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise AudioRefused("The recording's size does not match its header.")
    found: list[tuple[bytes, bytes]] = []
    at = 12
    while at < len(data):
        if len(found) == MAX_CHUNKS:
            raise AudioRefused("The recording has too many parts.")
        if at + _CHUNK.size > len(data):
            raise AudioRefused("The recording is cut off.")
        name, size = _CHUNK.unpack_from(data, at)
        start = at + _CHUNK.size
        at = start + size + size % 2
        if at > len(data):
            raise AudioRefused("The recording is cut off.")
        found.append((name, data[start : start + size]))
    return found


def _frame(fmt: bytes) -> tuple[int, int]:
    """The sample rate and the bytes in one frame.

    Args:
        fmt: The content of the ``fmt`` chunk.

    Returns:
        Frames per second and bytes per frame.

    Raises:
        AudioRefused: The format is not 16-bit PCM at an accepted rate, or contradicts itself.
    """
    if len(fmt) < _FMT.size:
        raise AudioRefused("The recording's format is cut off.")
    tag, channels, rate, byte_rate, align, bits = _FMT.unpack_from(fmt)
    if tag != 1 or bits != 16:
        raise AudioRefused("The recording is not 16-bit PCM.")
    if channels not in {1, 2}:
        raise AudioRefused("The recording is not mono or stereo.")
    if not MIN_RATE <= rate <= MAX_RATE:
        raise AudioRefused("The recording's sample rate is not accepted.")
    if align != channels * 2 or byte_rate != rate * align:
        raise AudioRefused("The recording's format does not add up.")
    return rate, align


def check_wav(data: bytes) -> float:
    """Check a recording and give its length.

    Args:
        data: The whole WAV file.

    Returns:
        The length in seconds, above 0 and at most :data:`MAX_SECONDS`.

    Raises:
        AudioRefused: The recording is not a plain WAV file of an accepted size and length.
    """
    chunks = _chunks(data)
    if [name for name, _ in chunks if name in {b"fmt ", b"data"}] != [b"fmt ", b"data"]:
        raise AudioRefused("The recording must have one format part and then one sound part.")
    parts = dict(chunks)
    rate, align = _frame(parts[b"fmt "])
    frames, rest = divmod(len(parts[b"data"]), align)
    if rest:
        raise AudioRefused("The recording ends inside a sample.")
    if not 0 < frames <= MAX_SECONDS * rate:
        raise AudioRefused("The recording has no sound or is too long.")
    return frames / rate
