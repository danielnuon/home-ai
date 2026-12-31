---
id: af1t-extract-tests
kind: test
risk: R1
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af1-extract]
allowed_paths:
  - tests/aiplatform/test_af1t_extract_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_af1t_extract_edges.py
  - ruff check tests/aiplatform/test_af1t_extract_edges.py
  - ruff format --check tests/aiplatform/test_af1t_extract_edges.py
---
# Files in chat: every refusal and name

## Goal
Create tests/aiplatform/test_af1t_extract_edges.py. Change no other file.

## Tests
Pass a made-up `pdf` function that returns pages or raises `PdfError`.
- `label`: `a<b>"c".txt` gives underscores; blank runs become one space; 200 characters are cut to MAX_NAME and keep ".pdf"; "" and "///" give "file", ".txt" gives "file.txt". For all, `label(label(x)) == label(x)`.
- `split`: the pieces joined are the text; a piece ends after the last newline that fits; MAX_CHARS exactly isn't cut, one more is; "\r\n" and "\r" become "\n"; "" gives no pieces.
- `extract`, each with the exact text, no `__cause__` and without the name in it: MAX_FILE_BYTES + 1 bytes TOO_BIG (exactly MAX_FILE_BYTES is fine); b"" EMPTY; no ending WRONG_KIND; ".pdf" without "%PDF-", or with it from byte 1,024 on, UNREADABLE; blank pages SCANNED; `PdfError("password")` PASSWORD; `PdfError("unreadable")` and a RuntimeError UNREADABLE; a ".txt" that holds "%PDF-" or a NUL WRONG_KIND; only blanks EMPTY.
- `pdf` isn't called for a text file. ".PDF" and ".Csv" work. `cut` comes from `pdf` or from `split`.
- UTF-8 with and without its mark, UTF-16 of both kinds, and the Windows-1252 bytes for "caf\xe9" are read right.

## Read only these
- `cat src/aiplatform/chat_files/extract.py`
- `sed -n '/^class PdfError/,/^def pages_of/p' src/aiplatform/chat_files/pdf_child.py`

## Boundaries
Only the listed path. The code is right already, so every test passes as soon as it is written; if one can't, leave it out and say which. No network, no new packages, only made-up values.

## Done when
All checks pass.
