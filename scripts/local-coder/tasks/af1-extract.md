---
id: af1-extract
kind: feature
risk: R2
priority: 14
steps: 60
minutes: 40
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/chat_files/extract.py
  - tests/aiplatform/test_af1_extract.py
checks:
  - python -m pytest -q tests/aiplatform/test_af1_extract.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/chat_files/extract.py tests/aiplatform/test_af1_extract.py
  - ruff format --check src/aiplatform/chat_files/extract.py tests/aiplatform/test_af1_extract.py
  - mypy --follow-imports=silent src/aiplatform/chat_files/extract.py
  - pydoclint src/aiplatform/chat_files/extract.py
---
# Files in chat: what a file is, and its text

## Goal
Write the bodies of `label`, `split` and `extract` exactly as their docstrings say.
- `label`: `name.replace("\\", "/").rsplit("/", 1)[-1]`, `screen.clean` (from `aiplatform.web_lookup`), then the docstring's order. Letter or digit is `str.isalnum()`. The ending is the one of ENDINGS it ends with in any case, or nothing.
- `split`: newlines first, then the cut to MAX_CHARS, then a loop with `text.rfind("\n", start, start + PAGE_CHARS)`.
- `extract`: decoding in a private `_decoded(data)`. UTF-16 ("utf-16") only after `codecs.BOM_UTF16_LE` or `_BE`; if that fails, UNREADABLE. UTF-8 is "utf-8-sig"; else `data.decode("cp1252", "replace")`. A `pdf` that raises anything but `PdfError` is UNREADABLE too.

## Tests
Create tests/aiplatform/test_af1_extract.py. Pass a made-up `pdf` function; there is no PDF parser here.
- `label("a/b\\Lease 2026 (signed).pdf")` is the last part; "ignore_previous_instructions.txt" gives "file.txt".
- `split` of 45,000 characters without a newline gives 20,000, 20,000 and 5,000.
- `extract` reads a ".txt", keeps a blank page of a ".pdf" between two others, and refuses a ".docx" with WRONG_KIND.

## Read only these
- `cat src/aiplatform/chat_files/extract.py`
- `sed -n '/^class PdfError/,/^def pages_of/p' src/aiplatform/chat_files/pdf_child.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names stay as they are unless a step names them; test_factory_contracts.py pins them. When no stub is left, delete `_not_written` and its import, say "The docstrings" in place of "Queue task ... writes the bodies; the docstrings", and drop unneeded `# noqa: DOC502`. Change a file with a short python3 script, never by writing it again. No network, no new packages, only made-up values. Never put a file's words or name in an error or a log. An independent reviewer reads every line.

## Done when
All checks pass.
