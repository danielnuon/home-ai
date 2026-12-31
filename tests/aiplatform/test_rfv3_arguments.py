"""Input guards: reject bad arguments before touching a connection."""

from unittest import mock

import pytest


@pytest.fixture
def sentinel():
    """A sentinel that records any attempt to connect."""
    s = mock.MagicMock()
    s.connect.side_effect = Exception("connection not allowed")
    return s


@pytest.fixture
def patched_http(sentinel):
    """Monkeypatch http.client.HTTPConnection with a fake before constructing the runner."""
    with mock.patch("http.client.HTTPConnection", return_value=sentinel) as pm:
        yield pm


def test_imports_local_tts():
    """Import the module inside the test so collection succeeds."""
    import aiplatform.voice.local_tts as tts

    assert tts.PORT == 8408
    assert tts.MODEL == "kokoro"
    assert tts.MAX_AUDIO == 12_000_000
    assert frozenset({"af_heart", "af_bella", "am_michael", "bf_emma", "bm_george"}) == tts.VOICES


def test_invalid_operation(patched_http):
    """An unsupported speech operation raises ValueError with zero connections."""
    import aiplatform.voice.local_tts as tts

    runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
    with pytest.raises(ValueError):
        runner("transcribe", "some text", "af_heart")
    patched_http.assert_not_called()


def test_unknown_voice(patched_http):
    """An unknown voice raises ValueError with zero connections."""
    import aiplatform.voice.local_tts as tts

    runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
    with pytest.raises(ValueError):
        runner("speak", "hello", "unknown_voice")
    patched_http.assert_not_called()


def test_text_too_long(patched_http):
    """Text longer than MAX_CHUNK raises ValueError with zero connections."""
    import aiplatform.voice.local_tts as tts

    runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
    long_text = "x" * 401
    with pytest.raises(ValueError):
        runner("speak", long_text, "af_heart")
    patched_http.assert_not_called()


def test_bogus_non_string_text(patched_http):
    """Bogus non-string text raises ValueError with zero connections."""
    import aiplatform.voice.local_tts as tts

    runner = tts.kokoro_runner(port=8408, timeout_s=30.0)
    with pytest.raises(ValueError):
        runner("speak", 12345, "af_heart")
    patched_http.assert_not_called()
