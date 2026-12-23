---
id: rfv1-wav-check
kind: feature
risk: R1
priority: 65
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/voice/audio.py
  - tests/aiplatform/test_rfv1_wav_check.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfv1_wav_check.py
  - ruff check src/aiplatform/voice/audio.py tests/aiplatform/test_rfv1_wav_check.py
  - ruff format --check src/aiplatform/voice/audio.py tests/aiplatform/test_rfv1_wav_check.py
  - mypy --follow-imports=silent src/aiplatform/voice/audio.py
  - pydoclint src/aiplatform/voice/audio.py
---
# Voice: check a recording before anything reads it

## Goal
Create src/aiplatform/voice/audio.py with `MAX_BYTES = 12_000_000`, `MAX_SECONDS = 120.0`, `class AudioRefused(ValueError)` and `check_wav(data: bytes) -> float`, which returns the length in seconds.
Read the RIFF chunks by hand with `struct`, never with a decoder: "RIFF", a size, "WAVE", then chunks of a 4-byte id, a little-endian size and padding to even length. Raise `AudioRefused` with a short plain sentence for: empty data or data over MAX_BYTES; a missing or repeated "fmt " or "data" chunk; "data" before "fmt "; a format tag other than 1 (PCM); a channel count other than 1 or 2; a sample rate outside 8,000 to 48,000; bits per sample other than 16; a byte rate or block align that does not match them; a chunk that runs past the end; a data size that is not a whole number of frames; more than 64 chunks; and a length of 0 or over MAX_SECONDS. A RIFF size larger than the data is refused; bytes after it are refused too. Unknown chunks are skipped.

## Tests
Create tests/aiplatform/test_rfv1_wav_check.py:
Build files with the standard `wave` module and by hand with `struct`.
- One second of silence at 16 kHz mono and at 48 kHz stereo return 1.0; an extra "LIST" chunk of odd length is skipped.
- One case per refusal.
- Hypothesis (at most 200 examples): any bytes, and a valid file with one byte changed, give a float or AudioRefused and nothing else.

## Read only these
- `sed -n 1,34p src/aiplatform/voice/speech.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
