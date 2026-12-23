---
id: rfv3-speech-client
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
gates: [done:rfv1-wav-check, done:rfv2-speech-chunks]
allowed_paths:
  - src/aiplatform/voice/local_tts.py
  - tests/aiplatform/test_rfv3_speech_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfv3_speech_client.py
  - ruff check src/aiplatform/voice/local_tts.py tests/aiplatform/test_rfv3_speech_client.py
  - ruff format --check src/aiplatform/voice/local_tts.py tests/aiplatform/test_rfv3_speech_client.py
  - mypy --follow-imports=silent src/aiplatform/voice/local_tts.py
  - pydoclint src/aiplatform/voice/local_tts.py
---
# Voice: ask the speech server on this Mac

## Goal
Create src/aiplatform/voice/local_tts.py. Kokoro-82M runs behind a small server on this Mac that offers the common `POST /v1/audio/speech` call. This is only the client; it installs and starts nothing.
- `PORT = 8408`, `MODEL = "kokoro"`, `MAX_AUDIO = audio.MAX_BYTES`, `VOICES = frozenset({"af_heart", "af_bella", "am_michael", "bf_emma", "bm_george"})`, `class SpeechUnavailable(ConnectionError)`.
- `kokoro_runner(port: int = PORT, timeout_s: float = 30.0) -> Callable[..., bytes]` returns `run(op, text, voice)`, the runner `voice.speech.speak` calls. An `op` other than "speak", a voice outside VOICES or text over `chunks.MAX_CHUNK` characters raises `ValueError` before any connection.
- It uses `http.client.HTTPConnection("127.0.0.1", port, ...)`. The host is fixed, no proxy variable applies and no redirect is followed. The JSON body is `{"model", "input", "voice", "response_format": "wav"}`.
- `timeout_s` is a deadline for the whole call, not for each read: read in pieces of at most 64 KiB, and before each one set the socket's timeout to the time that is left (`time.monotonic`). No time left counts as `TimeoutError`.
- It reads at most MAX_AUDIO + 1 bytes. A status other than 200, a larger answer, `OSError` and `http.client.HTTPException` raise `SpeechUnavailable`; its message has the status or the error's class name and never the text. The WAV must pass `check_wav`; `AudioRefused` becomes `SpeechUnavailable`.

## Tests
Create tests/aiplatform/test_rfv3_speech_client.py:
Run a tiny `http.server` on 127.0.0.1 port 0 in a thread.
- A good answer returns the bytes, and the server saw the exact JSON and path.
- 500, a redirect to another path (not followed), non-WAV bytes, an over-size answer (monkeypatch the limit), a closed port and a server slower than the timeout each raise SpeechUnavailable, and the message does not hold the text.
- A server that sends one byte every 0.05 seconds is given up on within about `timeout_s=0.5`.
- A bad op, a bad voice and long text raise ValueError and the server saw nothing.
- With HTTP_PROXY set to a closed port the call still works.
- `speak("Hi", "af_heart", kokoro_runner(port))` works.

## Read only these
- `cat src/aiplatform/voice/speech.py`
- `grep -n '^def \|^class \|^[A-Z_]* =' src/aiplatform/voice/audio.py src/aiplatform/voice/chunks.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
