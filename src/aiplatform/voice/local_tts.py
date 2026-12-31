"""The client for the reading voice: a Kokoro-82M server on this Mac.

The server offers the common ``POST /v1/audio/speech`` call on loopback. This installs and starts
nothing. The host is fixed, so no proxy variable applies, and no redirect is followed. No error
message or log holds the text.
"""

import http.client
import json
import socket
import time
from collections.abc import Callable

from aiplatform.voice.audio import MAX_BYTES, AudioRefused, check_wav
from aiplatform.voice.chunks import MAX_CHUNK

PORT = 8408
MODEL = "kokoro"
MAX_AUDIO = MAX_BYTES
"""The largest answer, the same as the largest recording."""
VOICES = frozenset({"af_heart", "af_bella", "am_michael", "bf_emma", "bm_george"})
READ_SIZE = 64 * 1024
_HOST = "127.0.0.1"


class SpeechUnavailable(ConnectionError):
    """The voice server didn't give usable sound. The message never holds the text."""


def ready(port: int = PORT, timeout_s: float = 0.5) -> bool:
    """Whether something listens on the voice server's port."""
    try:
        with socket.create_connection((_HOST, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def _left(sock: socket.socket | None, deadline: float) -> None:
    """Give the next read only the time that is left.

    Args:
        sock: The connection's socket.
        deadline: When the whole call must be over, by ``time.monotonic``.

    Raises:
        TimeoutError: No time is left.
    """
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError
    if sock is not None and sock.fileno() != -1:  # closed by itself once all was read
        sock.settimeout(left)


def _answer(conn: http.client.HTTPConnection, body: bytes, deadline: float) -> bytes:
    """Send the request and read the whole answer.

    Args:
        conn: A new connection.
        body: The request as JSON.
        deadline: When the whole call must be over.

    Returns:
        The answer's bytes.

    Raises:
        SpeechUnavailable: Another status than 200, or an answer over ``MAX_AUDIO``.
    """
    conn.request(
        "POST", "/v1/audio/speech", body=body, headers={"Content-Type": "application/json"}
    )
    sock = getattr(conn, "sock", None)
    _left(sock, deadline)
    response = conn.getresponse()
    if response.status != 200:
        raise SpeechUnavailable(f"the voice server answered {response.status}")
    found = bytearray()
    while len(found) <= MAX_AUDIO:
        _left(sock, deadline)  # kept from above: the connection drops its own reference
        part = response.read1(min(READ_SIZE, MAX_AUDIO + 1 - len(found)))
        if not part:
            return bytes(found)
        found += part
    raise SpeechUnavailable("the voice server sent too much")


def kokoro_runner(
    port: int = PORT, timeout_s: float = 30.0, speed: float = 1.0
) -> Callable[..., bytes]:
    """The runner ``voice.speech.speak`` calls.

    Args:
        port: The server's port on 127.0.0.1.
        timeout_s: The most time for a whole call, not for each read.
        speed: How fast it reads; 1.0 is the voice's own pace and is left out of the request.

    Returns:
        ``run(op, text, voice)``, which returns a checked WAV file. It raises ``ValueError``
        before connecting for another operation, voice or length, and ``SpeechUnavailable`` when
        the server doesn't give usable sound in time.
    """

    def run(op: str, text: str, voice: str) -> bytes:
        """Read one piece of text aloud."""
        if op != "speak" or voice not in VOICES:
            raise ValueError("unknown operation or voice")
        if not isinstance(text, str) or not text or len(text) > MAX_CHUNK:
            raise ValueError(f"text must be 1 to {MAX_CHUNK} characters")
        asked: dict[str, object] = {
            "model": MODEL,
            "input": text,
            "voice": voice,
            "response_format": "wav",
        }
        if speed != 1.0:
            asked["speed"] = speed
        deadline = time.monotonic() + timeout_s
        conn = http.client.HTTPConnection(_HOST, port, timeout=timeout_s)
        try:
            sound = _answer(conn, json.dumps(asked).encode(), deadline)
            check_wav(sound)
        except SpeechUnavailable:
            raise
        except (OSError, http.client.HTTPException, AudioRefused) as exc:
            raise SpeechUnavailable(f"no usable sound ({type(exc).__name__})") from None
        finally:
            conn.close()
        return sound

    return run
