"""The reading voice's client against a small real server on loopback."""

import contextlib
import io
import json
import threading
import time
import wave
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from aiplatform.voice import local_tts
from aiplatform.voice.local_tts import SpeechUnavailable, kokoro_runner, ready

WORDS = "made-up private words"


def _wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as made:
        made.setparams((1, 2, 16_000, 0, "NONE", ""))
        made.writeframes(b"\x00" * 3_200)
    return out.getvalue()


Handler = Callable[[BaseHTTPRequestHandler], None]


@pytest.fixture
def server() -> Iterator[Callable[[Handler], tuple[int, list[tuple[str, dict[str, Any]]]]]]:
    """Starts a server that answers with the given function; gives its port and what it saw."""
    running: list[HTTPServer] = []

    def start(answer: Handler) -> tuple[int, list[tuple[str, dict[str, Any]]]]:
        seen: list[tuple[str, dict[str, Any]]] = []

        class Voice(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                """Say nothing."""

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path, json.loads(body)))
                with contextlib.suppress(OSError):  # the client gave up, as some tests want
                    answer(self)

        made = HTTPServer(("127.0.0.1", 0), Voice)
        running.append(made)
        threading.Thread(target=made.serve_forever, daemon=True).start()
        return made.server_port, seen

    yield start
    for made in running:
        made.shutdown()
        made.server_close()


def _send(status: int, body: bytes, **headers: str) -> Handler:
    def answer(to: BaseHTTPRequestHandler) -> None:
        to.send_response(status)
        for name, value in headers.items():
            to.send_header(name, value)
        to.send_header("Content-Length", str(len(body)))
        to.end_headers()
        to.wfile.write(body)

    return answer


def test_a_good_answer_and_the_speed_asked_for(server: Any) -> None:
    """The WAV comes back unchanged; only another speed than normal is named."""
    port, seen = server(_send(200, _wav()))
    assert kokoro_runner(port)("speak", WORDS, "af_heart") == _wav()
    assert kokoro_runner(port, speed=1.2)("speak", WORDS, "bm_george") == _wav()
    first, second = (body for _path, body in seen)
    assert "speed" not in first and second["speed"] == 1.2 and second["voice"] == "bm_george"


@pytest.mark.parametrize(
    "answer",
    [
        _send(500, b"broken"),
        _send(302, b"", Location="/v1/elsewhere"),
        _send(200, b"not a recording"),
        _send(200, b""),
        _send(200, _wav()[:-10]),
    ],
)
def test_an_unusable_answer_is_unavailable(server: Any, answer: Handler) -> None:
    """Errors, redirects and anything but a whole WAV raise, with one request and no words."""
    port, seen = server(answer)
    with pytest.raises(SpeechUnavailable) as caught:
        kokoro_runner(port)("speak", WORDS, "af_heart")
    assert WORDS not in str(caught.value) and len(seen) == 1


def test_too_large_an_answer_is_cut_off(server: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """One byte over the limit is refused; the limit itself is fine."""
    port, _ = server(_send(200, _wav()))
    monkeypatch.setattr(local_tts, "MAX_AUDIO", len(_wav()))
    assert kokoro_runner(port)("speak", WORDS, "af_heart") == _wav()
    monkeypatch.setattr(local_tts, "MAX_AUDIO", len(_wav()) - 1)
    with pytest.raises(SpeechUnavailable, match="too much"):
        kokoro_runner(port)("speak", WORDS, "af_heart")


def test_a_trickling_server_is_given_up_on(server: Any) -> None:
    """The time limit is for the whole call: a byte now and then doesn't stretch it."""

    def trickle(to: BaseHTTPRequestHandler) -> None:
        to.send_response(200)
        to.send_header("Content-Length", "5000")
        to.end_headers()
        for _ in range(100):
            to.wfile.write(b"x")
            to.wfile.flush()
            time.sleep(0.05)

    port, _ = server(trickle)
    start = time.monotonic()
    with pytest.raises(SpeechUnavailable):
        kokoro_runner(port, timeout_s=0.5)("speak", WORDS, "af_heart")
    assert time.monotonic() - start < 2


def test_ready_follows_the_port(server: Any) -> None:
    """Something listening is ready; after it stops, neither ready nor speaking works."""
    port, _ = server(_send(200, _wav()))
    assert ready(port)
    assert not ready(1)
    with pytest.raises(SpeechUnavailable):
        kokoro_runner(1)("speak", WORDS, "af_heart")
