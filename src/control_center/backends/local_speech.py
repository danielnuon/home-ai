"""Speech on the installed Brain: recordings and replies stay on this Mac, and in no log.

Dictation needs the Mac bridge's speech operation, which isn't built, so it says it isn't set up.
"""

import base64
import binascii
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from aiplatform.voice import local_tts, speech
from aiplatform.voice.audio import AudioRefused, check_wav
from aiplatform.voice.chunks import speech_chunks
from aiplatform.voice.local_tts import SpeechUnavailable
from aiplatform.voice.turn import dictate
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.contract.speech import (
    Dictation,
    ReadingSpeed,
    ReadingVoice,
    SpeakRequest,
    SpeechOverview,
    SpeechPart,
    SpokenReply,
    Transcript,
)

TEXT_MAX = 4_000
"""Longest transcript handed to the message box."""
BUSY_WAIT_S = 10.0
"""How long a request waits for the one before it. Stopping a reply and starting another leaves
the old piece running for a moment, so refusing at once would fail an ordinary tap."""
VOICES: dict[ReadingVoice, str] = {
    "heart": "af_heart",
    "bella": "af_bella",
    "michael": "am_michael",
    "george": "bm_george",
}
SPEEDS: dict[ReadingSpeed, float] = {"slower": 0.85, "normal": 1.0, "faster": 1.2}

Runner = Callable[..., str]


def _recording(body: Dictation) -> bytes:
    """The recording's bytes, checked.

    Args:
        body: The request.

    Returns:
        A plain WAV file.

    Raises:
        ConflictError: It isn't base64, or not a recording Brain accepts.
    """
    try:
        sound = base64.b64decode(body.audio_base64, validate=True)
        check_wav(sound)
    except AudioRefused as exc:
        raise ConflictError(str(exc)) from None
    except (binascii.Error, ValueError):
        raise ConflictError("The recording can't be read. Try again.") from None
    return sound


class LocalSpeech:
    """`Speech` on this Mac's own voice server and dictation."""

    def __init__(
        self,
        tts: Callable[[float], Callable[..., bytes]] = lambda speed: local_tts.kokoro_runner(
            speed=speed
        ),
        stt: Runner | None = None,
        fallback: Runner | None = None,
        tts_ready: Callable[[], bool] = local_tts.ready,
        busy_wait_s: float = BUSY_WAIT_S,
    ) -> None:
        """Keep the runners.

        Args:
            tts: Gives the reading runner for a speed.
            stt: The dictation runner, None while the Mac bridge has none.
            fallback: Tried once when ``stt`` doesn't answer.
            tts_ready: Whether the voice server listens.
            busy_wait_s: How long a request waits for the one before it.
        """
        self._tts, self._tts_ready = tts, tts_ready
        self._stt, self._fallback = stt, fallback
        self._busy_wait_s = busy_wait_s
        self._reading, self._hearing = threading.Lock(), threading.Lock()
        self._read_s: float | None = None
        self._heard_s: float | None = None

    @contextmanager
    def _turn(self, lock: threading.Lock) -> Iterator[None]:
        """Wait a moment for the one before; then give up with `ConflictError`."""
        if not lock.acquire(timeout=self._busy_wait_s):
            raise ConflictError("Still busy with the last one. Try again in a moment.")
        try:
            yield
        finally:
            lock.release()

    def overview(self) -> SpeechOverview:
        """What answers right now, and how long the last ones took."""
        return SpeechOverview(
            dictation=SpeechPart(ready=self._stt is not None, seconds=self._heard_s),
            reading=SpeechPart(ready=self._tts_ready(), seconds=self._read_s),
        )

    def transcribe(self, body: Dictation) -> Transcript:
        """The words of a recording."""
        if self._stt is None:
            raise ConflictError("Dictation isn't set up on this Mac yet.")
        sound = _recording(body)
        with self._turn(self._hearing):
            start = time.monotonic()
            try:
                text = self._hear(sound, self._stt)
            except OSError:
                raise ConflictError(
                    "Dictation isn't answering. Type the message instead."
                ) from None
            self._heard_s = round(time.monotonic() - start, 1)
        return Transcript(text=text.strip()[:TEXT_MAX])

    def _hear(self, sound: bytes, stt: Runner) -> str:
        """Run dictation on a private file that is gone afterwards, whatever happens."""
        with TemporaryDirectory(prefix="brain-") as folder:  # made with mode 0700
            path = Path(folder) / "recording.wav"
            path.touch(mode=0o600)
            path.write_bytes(sound)
            if self._fallback is None:
                return speech.transcribe(str(path), stt)
            return dictate(str(path), stt, self._fallback)

    def speak(self, body: SpeakRequest) -> SpokenReply:
        """One piece of a reply as sound, with its words."""
        pieces = speech_chunks(body.text)
        if not pieces and body.piece == 0:
            return SpokenReply(clips=[])
        if body.piece >= len(pieces):
            raise NotFoundError("There is nothing more to read.")
        words = pieces[body.piece]
        with self._turn(self._reading):
            start = time.monotonic()
            try:
                sound = speech.speak(words, VOICES[body.voice], self._tts(SPEEDS[body.speed]))
            except SpeechUnavailable:
                raise ConflictError(
                    "Reading aloud isn't available right now. The reply is on screen."
                ) from None
            self._read_s = round(time.monotonic() - start, 1)
        clip = base64.b64encode(sound).decode("ascii")
        return SpokenReply(clips=[clip], texts=[words], pieces=len(pieces))
