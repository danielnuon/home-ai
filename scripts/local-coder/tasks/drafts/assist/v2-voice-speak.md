---
id: v2-voice-speak
kind: feature
priority: 35
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - src/aiplatform/voice/speech.py
  - tests/aiplatform/test_voice_speak.py
depends_on:
  - v1-voice-transcribe
checks:
  - python -m pytest -q tests/aiplatform/test_voice_speak.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/voice/speech.py tests/aiplatform/test_voice_speak.py
  - ruff format --check src/aiplatform/voice/speech.py tests/aiplatform/test_voice_speak.py
---
# Voice: write `speak` body

## Goal
Write the body of `speak` in `src/aiplatform/voice/speech.py` exactly as its docstring says.
Create `tests/aiplatform/test_voice_speak.py` with the tests below.

## Read only these
- `sed -n '/^def speak(/,/^$/p' src/aiplatform/voice/speech.py` (the function you write).

## Rules
- Do not change any docstring, signature, or constant (pinned by
  `tests/aiplatform/test_factory_contracts.py`; never edit that file). Remove only the `_ = ...` and `_not_written("v2-voice-speech")` lines.
- This is the last body in the file: also delete `_not_written` and the `NoReturn` import.
- Delete the `# noqa: DOC502 ...` comment after your function's docstring (your body now raises).
- Standard library only. No network, no new files other than the test file.
- The runner is a `Callable[..., Any]`. Call it with `runner("speak", text, voice)` and return the bytes result.
- If *text* is empty, raise `ValueError`.
- If *voice* is not a recognised identifier (non-empty string), raise `ValueError`.
- If the runner raises, re-raise the exception.

## Tests to write
1. A runner that returns `b"\x00\x01\x02"` for `("speak", "hi", "en-US-1")` produces `b"\x00\x01\x02"`.
2. A runner that returns `b""` (empty bytes) is returned as-is.
3. `ValueError` is raised when *text* is empty.
4. `ValueError` is raised when *voice* is empty.
5. A runner that raises `RuntimeError("tts error")` re-raises it.

## Done when
Every command under `checks` passes.
