"""Speech for the offline preview and tests: a fixed transcript and silent clips."""

import base64
import io
import wave

from aiplatform.voice.chunks import speech_chunks
from control_center.backends.errors import NotFoundError
from control_center.contract.speech import (
    Dictation,
    SpeakRequest,
    SpeechOverview,
    SpeechPart,
    SpokenReply,
    Transcript,
)


class MockSpeech:
    """Answers at once and always the same: no microphone, speaker or model is used."""

    def overview(self) -> SpeechOverview:
        """Both parts ready, with sample times."""
        return SpeechOverview(
            dictation=SpeechPart(ready=True, seconds=0.9),
            reading=SpeechPart(ready=True, seconds=1.2),
        )

    def transcribe(self, body: Dictation) -> Transcript:
        """The same words for every recording."""
        del body
        return Transcript(text="Remind me to water the plants.")

    def speak(self, body: SpeakRequest) -> SpokenReply:
        """The piece's real words with a 0.1-second silent clip."""
        pieces = speech_chunks(body.text)
        if not pieces and body.piece == 0:
            return SpokenReply(clips=[])
        if body.piece >= len(pieces):
            raise NotFoundError("There is nothing more to read.")
        clip = base64.b64encode(_make_silence_wav()).decode("ascii")
        return SpokenReply(clips=[clip], texts=[pieces[body.piece]], pieces=len(pieces))


def _make_silence_wav() -> bytes:
    """0.1 s of mono 16-bit PCM silence at 16 000 Hz."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00" * (16_000 * 2 // 10))
    return buf.getvalue()
