---
id: rfv8-speech-pieces
kind: feature
risk: R1
priority: 62
steps: 60
minutes: 40
data_class: public
depends_on: [rfv7-speech-text]
allowed_paths:
  - src/aiplatform/voice/chunks.py
  - tests/aiplatform/test_rfv8_speech_pieces.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfv8_speech_pieces.py
  - ruff check src/aiplatform/voice/chunks.py tests/aiplatform/test_rfv8_speech_pieces.py
  - ruff format --check src/aiplatform/voice/chunks.py tests/aiplatform/test_rfv8_speech_pieces.py
  - mypy --follow-imports=silent src/aiplatform/voice/chunks.py
  - pydoclint src/aiplatform/voice/chunks.py
---
# Voice: cut a chat reply into pieces to speak

## Goal
Create src/aiplatform/voice/chunks.py with `MAX_CHUNK = 400`, `MAX_TOTAL = 6_000` and `speech_chunks(markdown: str) -> tuple[str, ...]`. The first try (rfv2) kept only the last 400 characters of each paragraph; no words may be lost here.
1. `_fit(sentence: str) -> list[str]`: while the rest is longer than MAX_CHUNK, cut at the larger of `rest.rfind(",", 0, MAX_CHUNK) + 1` and `rest.rfind(" ", 0, MAX_CHUNK + 1)`, or at MAX_CHUNK when that is 0 or less. Keep the stripped front as a part and go on with the stripped rest. Add the last rest unless it is empty.
2. For each string of `aiplatform.voice.speech_text.paragraphs(markdown)`: split it with `re.split(r"(?<=[.!?])\s+", paragraph)` and run `_fit` on every sentence. Join the parts with one space while the result is at most MAX_CHUNK long; when the next part doesn't fit, the current piece is finished and that part starts a new one. The end of a paragraph always finishes a piece. Never join across paragraphs.
3. Return the pieces in order. When the next piece would take the sum of the lengths over MAX_TOTAL, add "The rest is on screen." instead and stop.

## Tests
Create tests/aiplatform/test_rfv8_speech_pieces.py. Import from `aiplatform.voice.chunks`.
- "- one\n- two" gives ("one", "two"); "It costs 3.50 today. Fine." gives one piece, unchanged; "" gives ().
- The lengths of the pieces: "x" * 1000 gives [400, 400, 200]; "word " * 200 gives [399, 399, 199]; ("a" * 99 + ", ") * 10 gives [302, 302, 302, 100]; "Hi there. " * 100 gives [399, 399, 199].
- 30 paragraphs of "y" * 300, joined by "\n\n", give 21 pieces: 20 of 300 characters and "The rest is on screen.". 20 such paragraphs give 20 pieces and no closing sentence.
- No words are lost, for "word0 word1 ... word299 ": the pieces joined by a space equal the text without its last space.
- Hypothesis (at most 150 examples, text up to 2,000 characters): every piece is non-blank and at most MAX_CHUNK long, and the pieces without any blank space equal `"".join(paragraphs(text))` without any blank space.

## Read only these
- `grep -n -A12 "^def paragraphs" src/aiplatform/voice/speech_text.py`
- `sed -n 1,12p src/aiplatform/voice/speech.py` (the style of the folder)

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
