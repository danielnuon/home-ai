---
id: rfv7-speech-text
kind: feature
risk: R1
priority: 62
steps: 60
minutes: 40
data_class: public
replaces: [rfv2-speech-chunks]
allowed_paths:
  - src/aiplatform/voice/speech_text.py
  - tests/aiplatform/test_rfv7_speech_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfv7_speech_text.py
  - ruff check src/aiplatform/voice/speech_text.py tests/aiplatform/test_rfv7_speech_text.py
  - ruff format --check src/aiplatform/voice/speech_text.py tests/aiplatform/test_rfv7_speech_text.py
  - mypy --follow-imports=silent src/aiplatform/voice/speech_text.py
  - pydoclint src/aiplatform/voice/speech_text.py
---
# Voice: clean a chat reply for reading aloud

## Goal
Create src/aiplatform/voice/speech_text.py with `paragraphs(markdown: str) -> list[str]`: the reply's paragraphs and list items as plain words, one string each, in order. The first try (rfv2) glued list items together; this task and rfv8 replace it.

Use these patterns (each with a one-line docstring below it; wrap lines over 100 characters):
```
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u2028-\u202e\u2066-\u2069]")
_QUOTE = re.compile(r"^(?:>\s*)+")
_HEAD = re.compile(r"^#{1,6}\s+")
_ITEM = re.compile(r"^(?:[-*+]|\d{1,3}[.)])\s+")
_RULE = re.compile(r"^(?:[-*_]\s*){3,}$")
_LINK = re.compile(r"!?\[([^\[\]]{0,300})\]\([^()\s]{0,2000}\)")
_URL = re.compile(r"https?://\S+?(?=[.,;:!?)]*(?:\s|$))")
_EMPH = re.compile(r"(?<![\w*])([*_])(?=\S)([^*_]{1,300})(?<=\S)\1(?![\w*])")
```
Private `_inline(text: str) -> str`, in this order: `_LINK` becomes its words (`\1`); `_URL` becomes "a link"; remove every "**", "__" and "`"; `_EMPH` becomes `\2`; join `split()` with single spaces.

`paragraphs` walks the lines of `markdown.split("\n")`. First replace every `_CONTROL` match in a line by a space and strip the line. Collect text lines in a buffer; "flush" means: append `_inline(" ".join(buffer))` to the result unless it is empty, then clear the buffer. For each line, the first rule that fits:
1. It starts with "```": flush, append "Code is on screen.", skip every line up to and including the next one that starts with "```" (or to the end when none does).
2. It and the next line both start with "|": flush, append "A table is on screen.", skip all following lines that start with "|".
3. Remove a `_QUOTE` match from the front of the line, then go on with the rest:
4. It is empty or `_RULE` matches: flush.
5. `_HEAD` matches: flush, add the line without the mark to the buffer, flush.
6. `_ITEM` matches: flush, add the line without the mark to the buffer.
7. Anything else: add it to the buffer.
At the end flush once more. Put rules 1 and 2 in small helper functions if ruff says that `paragraphs` is too complex.

## Tests
Create tests/aiplatform/test_rfv7_speech_text.py. Import from `aiplatform.voice.speech_text`. One parametrized table with the exact list for each input:
- "- one\n- two" gives ["one", "two"]; "1. First\n2) Second" gives ["First", "Second"]; "  - nested item" gives ["nested item"]
- "# T\ntext\nmore" gives ["T", "text more"]; "a\n\n---\nb" gives ["a", "b"]
- "> q1\n> q2" gives ["q1 q2"]; "> - a\n> - b" gives ["a", "b"]
- "**b** and *i* and _i_ and `c()`" gives ["b and i and i and c()"]; "***both***" gives ["both"]
- "snake_case_name and 2 * 3 * 4" stays as it is
- "See https://e.com/x. Now" gives ["See a link. Now"]; "(https://e.com)" gives ["(a link)"]; "![pic](http://x/y.png) [w](http://a)" gives ["pic w"]
- "```\ncode" and "```\n```" both give ["Code is on screen."]; "before\n```py\nx\n```\nafter" gives ["before", "Code is on screen.", "after"]
- "|a|b|\n|-|-|\n|1|2|\nend" gives ["A table is on screen.", "end"]; "| one line" gives ["| one line"]
- "a\x00b\tc\u202e" gives ["a b c"]; "" gives []
Hypothesis (at most 150 examples, text up to 2,000 characters): no result is blank and none holds a newline.

## Read only these
- `sed -n 1,12p src/aiplatform/voice/speech.py` (the style of the folder)

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
