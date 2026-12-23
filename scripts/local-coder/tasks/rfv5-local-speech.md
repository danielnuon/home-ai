---
id: rfv5-local-speech
kind: feature
risk: R1
priority: 67
steps: 70
minutes: 45
data_class: public
gates: [done:rfv3-speech-client, done:rfv4-speech-contract, done:vt3-local-speech-turn]
allowed_paths:
  - src/control_center/backends/local_speech.py
  - src/control_center/wiring.py
  - tests/control_center/test_page_sources.py
  - docs/STATUS.md
  - tests/control_center/test_rfv5_local_speech.py
checks:
  - python -m pytest -q tests/control_center/test_rfv5_local_speech.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/local_speech.py src/control_center/wiring.py tests/control_center/test_page_sources.py tests/control_center/test_rfv5_local_speech.py
  - ruff format --check src/control_center/backends/local_speech.py src/control_center/wiring.py tests/control_center/test_page_sources.py tests/control_center/test_rfv5_local_speech.py
  - mypy --follow-imports=silent src/control_center/backends/local_speech.py src/control_center/wiring.py
  - pydoclint src/control_center/backends/local_speech.py src/control_center/wiring.py
---
# Voice: Brain's real speech backend

## Goal
Create src/control_center/backends/local_speech.py with `class LocalSpeech`, Brain's real `Speech`.
- `__init__(self, tts: Callable[..., bytes], stt: Callable[..., str] | None, fallback: Callable[..., str] | None = None, voice: str = "af_heart")`.
- `transcribe`: with `stt` None raise `ConflictError("Dictation isn't set up on this Mac yet.")`. Decode the base64 strictly (`validate=True`) and run `check_wav`; `binascii.Error` and `AudioRefused` become `ConflictError` with a plain sentence. Write the bytes to a file in a new private temporary folder (mode 0o700, file 0o600), call `voice.turn.dictate(path, stt, fallback)`, or `voice.speech.transcribe(path, stt)` without a fallback, and always delete the folder. `OSError` becomes `ConflictError("Dictation isn't answering. Type the message instead.")`. Text over 4,000 characters is cut there.
- `speak`: run `speech_chunks(body.text)` and `voice.speech.speak(chunk, voice, tts)` for each piece, in order, and return the clips as base64. No pieces gives an empty list. When a piece fails with `SpeechUnavailable`, raise `ConflictError("Reading aloud isn't available right now. The reply is on screen.")`.
- One request at a time: a second `speak` or `transcribe` while one runs raises `ConflictError("Still busy with the last recording.")` without waiting.
- Never log the audio, the text or a path.
In src/control_center/wiring.py use `LocalSpeech(kokoro_runner(), None)` when `live`, else `MockSpeech()`. The Mac speech bridge does not exist yet, so dictation answers "isn't set up" for now. In tests/control_center/test_page_sources.py change `EXPECTED["/speech"]` to "partial"; no other state changes. In docs/STATUS.md, in the Phase 2 row of the table, add one sentence: Brain can read replies aloud through a local speech server when one runs; dictation, the server itself and the Chat buttons are still open.

## Tests
Create tests/control_center/test_rfv5_local_speech.py:
Use fake runners and `wave`-made audio.
- A recording reaches the runner as an existing file with mode 0o600; afterwards the folder is gone, also when the runner raises.
- Bad base64, a non-WAV, no `stt`, and OSError each give ConflictError; a TimeoutError uses the fallback once.
- Two paragraphs give two clips in order; "" after cleaning gives none; a failing second piece gives ConflictError.
- A call during a blocked call gives ConflictError at once, and the next call works.
- With `caplog`, the text, the file path and the base64 never appear.

## Read only these
- `cat src/control_center/contract/speech.py`
- `cat src/aiplatform/voice/turn.py`
- `grep -n '^def \|^class \|^[A-Z_]* =' src/aiplatform/voice/*.py`
- `sed -n 1,40p src/control_center/backends/errors.py`
- `grep -n 'MockSpeech' src/control_center/wiring.py`
- `grep -n '"/speech"' tests/control_center/test_page_sources.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
