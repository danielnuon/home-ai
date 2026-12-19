---
id: v1-voice-transcribe
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/voice/speech.py
  - tests/aiplatform/test_voice_transcribe.py
checks:
  - python -m pytest -q tests/aiplatform/test_voice_transcribe.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/voice/speech.py tests/aiplatform/test_voice_transcribe.py
  - ruff format --check src/aiplatform/voice/speech.py tests/aiplatform/test_voice_transcribe.py
---
# Voice: write `transcribe` body

## Goal
Write the body of `transcribe` in `src/aiplatform/voice/speech.py` exactly as its docstring says.
Create `tests/aiplatform/test_voice_transcribe.py` with the tests below.

## Read only these
- `sed -n '/^def transcribe(/,/^def speak(/p' src/aiplatform/voice/speech.py` (the function you write).

## Rules
- Do not change any docstring, signature, or constant (pinned by
  `tests/aiplatform/test_factory_contracts.py`; never edit that file). Remove only the `_ = ...` and `_not_written("v1-voice-speech")` lines.
- Delete the `# noqa: DOC502 ...` comment after your function's docstring (your body now raises).
- Standard library only. No network, no new files other than the test file.
- The runner is a `Callable[..., Any]`. Call it with `runner("transcribe", audio_path)` and return the string result.
- If `audio_path` does not exist, raise `FileNotFoundError`.
- If the runner raises, re-raise the exception.

## Tests to write
1. A runner that returns `"hello world"` for `("transcribe", "/tmp/a.wav")` produces `"hello world"`.
2. A runner that returns `"  spaced  "` preserves whitespace.
3. `FileNotFoundError` is raised when the audio file does not exist.
4. A runner that raises `RuntimeError("offline")` re-raises it.
5. An empty string return from the runner is returned as is.

## Done when
Every command under `checks` passes.
