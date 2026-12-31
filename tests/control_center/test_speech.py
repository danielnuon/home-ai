"""Speech in Brain: the real backend on scripted runners, and the routes."""

import base64
import io
import logging
import stat
import threading
import wave
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aiplatform.voice.local_tts import VOICES as KOKORO_VOICES
from aiplatform.voice.local_tts import SpeechUnavailable
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.local_speech import SPEEDS, VOICES, LocalSpeech
from control_center.contract.speech import Dictation, SpeakRequest

MARK = "zebra-word"


def _wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as made:
        made.setparams((1, 2, 16_000, 0, "NONE", ""))
        made.writeframes(b"\x00" * 3_200)
    return out.getvalue()


SOUND = base64.b64encode(_wav()).decode()


class Reader:
    """A reading runner that notes each call and can be held or made to fail."""

    def __init__(self) -> None:
        """Ready to answer."""
        self.calls: list[tuple[float, str, str]] = []
        self.fail = False
        self.started, self.go_on = threading.Event(), threading.Event()
        self.go_on.set()

    def __call__(self, speed: float) -> Any:
        """The runner for a speed."""

        def run(_op: str, text: str, voice: str) -> bytes:
            self.calls.append((speed, text, voice))
            self.started.set()
            assert self.go_on.wait(10)
            if self.fail:
                raise SpeechUnavailable("no")
            return _wav()

        return run


def _speech(reader: Reader | None = None, **more: Any) -> LocalSpeech:
    return LocalSpeech(reader or Reader(), tts_ready=lambda: True, busy_wait_s=0.05, **more)


def test_every_choice_has_a_real_voice_and_speed() -> None:
    """What the page offers is what the voice server knows."""
    assert set(VOICES.values()) <= KOKORO_VOICES
    for voice in VOICES:
        for speed in SPEEDS:
            reader = Reader()
            _speech(reader).speak(SpeakRequest(text="Hi.", voice=voice, speed=speed))
            assert reader.calls == [(SPEEDS[speed], "Hi.", VOICES[voice])]


def test_a_reply_is_read_piece_by_piece() -> None:
    """Each request reads one piece and names its words; past the end there is nothing."""
    reader = Reader()
    speech = _speech(reader)
    first = speech.speak(SpeakRequest(text="One.\n\nTwo."))
    second = speech.speak(SpeakRequest(text="One.\n\nTwo.", piece=1))
    assert (first.texts, first.pieces, first.clips) == (["One."], 2, [SOUND])
    assert (second.texts, second.pieces) == (["Two."], 2)
    with pytest.raises(NotFoundError):
        speech.speak(SpeakRequest(text="One.\n\nTwo.", piece=2))
    empty = speech.speak(SpeakRequest(text="---"))
    assert (empty.clips, empty.texts, empty.pieces) == ([], [], 0)
    assert len(reader.calls) == 2


def test_a_voice_server_that_fails_says_so_and_frees_the_turn() -> None:
    """The next piece works after a failure, and the time is only kept for one that worked."""
    reader = Reader()
    speech = _speech(reader)
    reader.fail = True
    with pytest.raises(ConflictError, match="isn't available"):
        speech.speak(SpeakRequest(text="Hi."))
    assert speech.overview().reading.seconds is None
    reader.fail = False
    speech.speak(SpeakRequest(text="Hi."))
    assert speech.overview().reading.seconds is not None


def test_a_second_piece_waits_and_then_gives_up() -> None:
    """While one piece is made another is refused after the wait; dictation is not held up."""
    reader = Reader()
    reader.go_on.clear()
    speech = _speech(reader, stt=lambda _op, _path: "heard")
    worker = threading.Thread(target=speech.speak, args=(SpeakRequest(text="Hi."),))
    worker.start()
    try:
        assert reader.started.wait(10)
        with pytest.raises(ConflictError, match="Still busy"):
            speech.speak(SpeakRequest(text="Hi."))
        assert speech.transcribe(Dictation(audio_base64=SOUND)).text == "heard"
    finally:
        reader.go_on.set()
        worker.join(10)
    assert len(reader.calls) == 1


@pytest.mark.parametrize("fails", [False, True])
def test_a_recording_is_private_and_gone_afterwards(
    fails: bool, caplog: pytest.LogCaptureFixture
) -> None:
    """Only this user can read the file, it goes even after a failure, and no log names it."""
    seen: list[Path] = []

    def hear(_op: str, name: str) -> str:
        path = Path(name)
        seen.append(path)
        assert path.read_bytes() == _wav()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
        if fails:
            raise ConnectionError(MARK)
        return f" {MARK} " + "y" * 5_000

    caplog.set_level(logging.DEBUG)
    speech = _speech(stt=hear)
    if fails:
        with pytest.raises(ConflictError, match="isn't answering") as caught:
            speech.transcribe(Dictation(audio_base64=SOUND))
        assert MARK not in caught.value.reason
    else:
        text = speech.transcribe(Dictation(audio_base64=SOUND)).text
        assert text.startswith(MARK) and len(text) == 4_000
    assert not seen[0].parent.exists()
    assert MARK not in caplog.text and str(seen[0]) not in caplog.text


def test_dictation_tries_its_fallback_once() -> None:
    """A first service that doesn't answer in time is followed by the second."""

    def slow(_op: str, _path: str) -> str:
        raise TimeoutError

    speech = _speech(stt=slow, fallback=lambda _op, _path: "from the second")
    assert speech.transcribe(Dictation(audio_base64=SOUND)).text == "from the second"


@pytest.mark.parametrize("bad", ["not base64!", "abc", base64.b64encode(b"no sound").decode()])
def test_a_bad_recording_never_reaches_dictation(bad: str) -> None:
    """It gets a plain sentence that doesn't repeat it."""
    calls: list[str] = []
    speech = _speech(stt=lambda _op, path: calls.append(path) or "")
    with pytest.raises(ConflictError) as caught:
        speech.transcribe(Dictation(audio_base64=bad))
    assert calls == [] and bad not in caught.value.reason


def test_without_dictation_it_says_so() -> None:
    """The Mac bridge has no speech yet: the page shows it off and a try is refused."""
    speech = _speech()
    assert speech.overview().dictation.ready is False
    with pytest.raises(ConflictError, match="isn't set up"):
        speech.transcribe(Dictation(audio_base64=SOUND))


def test_the_routes_on_the_mock(client: TestClient) -> None:
    """All three answer; the sample clip comes with the piece's real words."""
    assert client.get("/api/v1/speech").json()["reading"]["ready"] is True
    heard = client.post("/api/v1/speech/transcribe", json={"audio_base64": SOUND})
    assert heard.json() == {"text": "Remind me to water the plants."}
    spoken = client.post("/api/v1/speech/speak", json={"text": "One.\n\nTwo.", "piece": 1}).json()
    assert spoken["texts"] == ["Two."] and spoken["pieces"] == 2
    late = client.post("/api/v1/speech/speak", json={"text": "One.", "piece": 1})
    assert late.status_code == 404


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("transcribe", {}),
        ("transcribe", {"audio_base64": ""}),
        ("transcribe", {"audio_base64": [MARK]}),
        ("speak", {"text": ""}),
        ("speak", {"text": MARK * 3_000}),
        ("speak", {"text": "Hi.", "voice": MARK}),
        ("speak", {"text": "Hi.", "speed": MARK}),
        ("speak", {"text": "Hi.", "piece": -1}),
        ("speak", {"other": MARK}),
    ],
)
def test_a_refused_body_is_not_sent_back_or_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture, path: str, body: dict[str, Any]
) -> None:
    """The answer names the field and the rule only; it can be the Owner's voice or words."""
    caplog.set_level(logging.DEBUG)
    answer = client.post(f"/api/v1/speech/{path}", json=body)
    assert answer.status_code == 422
    assert MARK not in answer.text and MARK not in caplog.text
    assert all(set(problem) == {"type", "loc", "msg"} for problem in answer.json()["detail"])
