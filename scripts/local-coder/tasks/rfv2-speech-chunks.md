---
id: rfv2-speech-chunks
kind: feature
risk: R1
priority: 65
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/voice/chunks.py
  - tests/aiplatform/test_rfv2_speech_chunks.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfv2_speech_chunks.py
  - ruff check src/aiplatform/voice/chunks.py tests/aiplatform/test_rfv2_speech_chunks.py
  - ruff format --check src/aiplatform/voice/chunks.py tests/aiplatform/test_rfv2_speech_chunks.py
  - mypy --follow-imports=silent src/aiplatform/voice/chunks.py
  - pydoclint src/aiplatform/voice/chunks.py
---
# Voice: turn a chat reply into speakable pieces

## Goal
Create src/aiplatform/voice/chunks.py with `MAX_CHUNK = 400`, `MAX_TOTAL = 6_000` and `speech_chunks(markdown: str) -> tuple[str, ...]`, for reading Atlas's replies aloud.
- Clean the text first. A fenced code block becomes "Code is on screen."; a table (two or more following lines that start with "|") becomes "A table is on screen."; a link `[words](address)` becomes its words; a bare http or https address becomes "a link"; heading, list, quote, emphasis and inline-code marks go, and their words stay; control characters go.
- Then split: every paragraph or list item ends a piece of speech. Join sentences up to MAX_CHUNK characters without crossing a paragraph. A sentence ends at ".", "!" or "?" followed by blank space. A sentence over the limit splits at the last comma or space that fits, or at the limit when there is none.
- Stop after MAX_TOTAL characters at a piece boundary and add "The rest is on screen.".
- No piece is blank, and each is at most MAX_CHUNK characters.

## Tests
Create tests/aiplatform/test_rfv2_speech_chunks.py:
- A table of small inputs with the exact pieces for each cleaning rule.
- "It costs 3.50 today. Fine." has two sentences, and 3.50 is not split.
- A 1,000-character sentence, with and without spaces.
- A long reply ends with the closing sentence and its other pieces total at most MAX_TOTAL.
- "" and "```\n```" (one piece: the code sentence).
- Hypothesis (at most 150 examples): every piece is non-blank and within the limit, and an unclosed fence does not hang or raise.

## Read only these
- `sed -n '/^def speak/,$p' src/aiplatform/voice/speech.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
