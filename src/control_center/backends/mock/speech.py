"""Mock speech backend for deterministic offline preview.

Provides silent-wave generation and a fixed transcription so the speech
preview works without any live audio hardware, network calls, or external
services.
"""

import base64
import io
import wave

from control_center.contract.speech import Dictation, SpeakRequest, SpokenReply, Transcript


class MockSpeech:
    """Deterministic speech mock for offline preview.

    ``transcribe`` always returns the same fixed text regardless of input.
    ``speak`` always returns a single 0.1 s mono PCM silence clip encoded
    as a strict base64 WAV blob.
    """

    def transcribe(self, body: Dictation) -> Transcript:
        """Return the fixed transcription text.

        Args:
            body: The dictation payload (ignored).

        Returns:
            A transcript with the static text.
        """
        return Transcript(text="Remind me to water the plants.")

    def speak(self, body: SpeakRequest) -> SpokenReply:
        """Return a single deterministic WAV silence clip.

        The WAV is 0.1 seconds, mono, 16 000 Hz, 16-bit PCM silence,
        encoded as a strict base64 string.

        Args:
            body: The speak request (ignored).

        Returns:
            A ``SpokenReply`` containing exactly one clip.
        """
        wav_bytes = _make_silence_wav()
        return SpokenReply(clips=[base64.b64encode(wav_bytes).decode("ascii")])


def _make_silence_wav() -> bytes:
    """Produce 0.1 s of mono 16-bit PCM silence at 16 000 Hz.

    Returns:
        Raw WAV file bytes ready for base64 encoding.
    """
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00" * (16_000 * 2 // 10))
    return buf.getvalue()
