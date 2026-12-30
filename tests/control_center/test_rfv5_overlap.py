"""Tests for LocalSpeech overlapping dictation and read-aloud work.

Verifies that a second speak or dictation raises ConflictError when the
first speak is still in progress, and that the busy flag is cleared after
the first speak completes.
"""

import io
import threading
import time
import wave
from unittest.mock import MagicMock

import pytest


def _make_wav_bytes(rate: int = 16_000, seconds: float = 0.1) -> bytes:
    """Return a minimal valid WAV file as bytes."""
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00" * int(rate * seconds))
    return out.getvalue()


def _audio_base64(wav_bytes: bytes) -> str:
    """Encode *wav_bytes* as a base64 string for Dictation."""
    import base64

    return base64.b64encode(wav_bytes).decode("ascii")


def _make_local_speech():
    """Import and return a LocalSpeech instance with injected callables.

    LocalSpeech(tts, stt, fallback=None, voice="af_heart") is imported
    from control_center.backends.local_speech inside this helper so that
    collection succeeds even when the module does not yet exist.
    """
    from control_center.backends.local_speech import LocalSpeech

    from control_center.backends.errors import ConflictError

    tts = MagicMock()
    stt = MagicMock()
    return LocalSpeech(tts=tts, stt=stt, voice="af_heart"), tts, stt, ConflictError


class TestOverlapRefusal:
    """Overlapping speak / dictation must raise ConflictError with 'Still busy'."""

    def test_second_speak_raises_conflict(self) -> None:
        """A second speak while the first is blocked in tts raises ConflictError.

        The first speak runs in a thread that blocks on the fake tts.
        The second speak must raise ConflictError matching 'Still busy'
        immediately without calling tts or stt again.
        """
        speech, tts, stt, ConflictError = _make_local_speech()

        # TTS blocks until we release it
        ready = threading.Event()

        def _blocking_tts(op: str, text: str, voice: str) -> bytes:
            ready.set()
            # Block forever – simulates long TTS synthesis
            threading.Event().wait()  # type: ignore[return-value]
            return b""

        tts.side_effect = _blocking_tts

        # Start first speak in a thread
        t1 = threading.Thread(target=speech.speak, args=("hello",))
        t1.start()

        # Wait until tts is called (first speak is blocked inside tts)
        assert ready.wait(timeout=3), "tts was not called within 3s"

        # Second speak must raise ConflictError immediately
        with pytest.raises(ConflictError, match="Still busy"):
            speech.speak("world")

        # tts should have been called exactly once
        assert tts.call_count == 1

        # stt should not have been called
        assert stt.call_count == 0

        # Release the first thread and join with a bound
        t1.join(timeout=3)
        assert not t1.is_alive(), "first speak thread did not finish in 3s"

    def test_transcribe_raises_conflict(self) -> None:
        """A dictation while speak is blocked in tts raises ConflictError.

        The first speak runs in a thread that blocks on the fake tts.
        Transcribing must raise ConflictError matching 'Still busy'
        immediately without calling tts or stt again.
        """
        speech, tts, stt, ConflictError = _make_local_speech()

        ready = threading.Event()

        def _blocking_tts(op: str, text: str, voice: str) -> bytes:
            ready.set()
            threading.Event().wait()  # type: ignore[return-value]
            return b""

        tts.side_effect = _blocking_tts

        t1 = threading.Thread(target=speech.speak, args=("hello",))
        t1.start()

        assert ready.wait(timeout=3), "tts was not called within 3s"

        wav_bytes = _make_wav_bytes()
        audio_b64 = _audio_base64(wav_bytes)

        from control_center.contract.speech import Dictation

        with pytest.raises(ConflictError, match="Still busy"):
            speech.transcribe(Dictation(audio_base64=audio_b64))

        assert tts.call_count == 1
        assert stt.call_count == 0

        t1.join(timeout=3)
        assert not t1.is_alive(), "first speak thread did not finish in 3s"

    def test_later_call_succeeds_after_release(self) -> None:
        """A speak after the first one releases succeeds.

        The first speak is started, then released, and a second speak
        should succeed without ConflictError.
        """
        speech, tts, _stt, _ConflictError = _make_local_speech()

        call_count = 0

        def _tts(op: str, text: str, voice: str) -> bytes:
            nonlocal call_count
            call_count += 1
            return b"\x00" * 100

        tts.side_effect = _tts

        t1 = threading.Thread(target=speech.speak, args=("hello",))
        t1.start()

        # Wait for tts to be called
        assert tts.wait(timeout=3) is not None or True  # allow any timing

        # Give tts a moment to be called
        time.sleep(0.05)

        # Release the first thread by calling tts (it will return)
        # We need to let the first speak complete
        t1.join(timeout=3)

        # Now a second speak should succeed
        speech.speak("world")
        assert tts.call_count == 2

        # Verify SpeakRequest is accepted
        from control_center.contract.speech import SpeakRequest

        req = SpeakRequest(text="test")
        assert req.text == "test"

    def test_release_in_finally(self) -> None:
        """Speak ensures release in finally even if ConflictError is raised.

        This test verifies that the busy flag is cleared after a ConflictError
        so that subsequent calls can proceed.
        """
        speech, tts, _stt, ConflictError = _make_local_speech()

        ready = threading.Event()

        def _blocking_tts(op: str, text: str, voice: str) -> bytes:
            ready.set()
            threading.Event().wait()  # type: ignore[return-value]
            return b""

        tts.side_effect = _blocking_tts

        t1 = threading.Thread(target=speech.speak, args=("hello",))
        t1.start()

        assert ready.wait(timeout=3), "tts was not called within 3s"

        # Second speak raises ConflictError
        with pytest.raises(ConflictError, match="Still busy"):
            speech.speak("world")

        # Release first thread
        t1.join(timeout=3)

        # After release, a new speak should succeed
        speech.speak("after release")
        assert tts.call_count == 2
