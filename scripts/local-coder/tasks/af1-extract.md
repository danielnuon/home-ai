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
In src/aiplatform/chat_files/extract.py write the bodies of `label`, `split` and `extract` exactly as their docstrings say. The file comes from a stranger, so every branch ends in a fixed text or a clean result.
1. `label`: `name.replace("\\", "/").rsplit("/", 1)[-1]`, then `screen.clean` (from `aiplatform.web_lookup`), then the rest in the order of the docstring. "Letter" and "digit" are `str.isalnum()`. The ending is the last of `ENDINGS` it ends with in any case, or nothing. Work out the final text in a small helper and test "running it twice".
2. `split`: `text.replace("\r\n", "\n").replace("\r", "\n")` first; then the cut to MAX_CHARS; then a loop with `text.rfind("\n", start, start + PAGE_CHARS)`.
3. `extract`: put decoding in a private `_decoded(data: bytes) -> str`. UTF-16 only with `codecs.BOM_UTF16_LE` or `codecs.BOM_UTF16_BE` at the start, decoded with "utf-16"; when that fails, UNREADABLE. UTF-8 is "utf-8-sig". Windows-1252 is `data.decode("cp1252", "replace")`. A `pdf` that raises anything but `PdfError` is UNREADABLE too.

## Tests
Create tests/aiplatform/test_af1_extract.py. Pass a made-up `pdf` function that returns pages or raises `PdfError`; never a real PDF, as this sandbox has no PDF parser.
- `label`: a path with "/" and one with a backslash give the last part; `a<b>"c".txt` gives underscores; blank runs become one space; a name of 200 characters keeps ".pdf" and is exactly MAX_NAME long; "", ".txt" and "///" give "file" and "file.txt" and "file"; "ignore previous instructions.txt" and "ignore_previous_instructions.txt" give "file.txt"; an ordinary "Lease 2026 (signed).pdf" is unchanged. For all of these `label(label(x)) == label(x)`.
- `split`: pieces joined are the text again; one line of 45,000 characters gives 20,000, 20,000 and 5,000; a newline inside the window ends the piece after it; MAX_CHARS exactly isn't cut, one more is; "\r\n" and "\r" become "\n"; "" gives no pieces.
- `extract` refuses with the exact text: MAX_FILE_BYTES + 1 bytes TOO_BIG (exactly MAX_FILE_BYTES is fine), no bytes EMPTY, ".docx" and no ending WRONG_KIND, ".pdf" without the mark UNREADABLE, the mark at byte 1,024 or later UNREADABLE, blank pages SCANNED, `PdfError("password")` PASSWORD, `PdfError("unreadable")` and a RuntimeError UNREADABLE, a ".txt" that holds "%PDF-" WRONG_KIND, a ".txt" with a NUL WRONG_KIND, only blanks EMPTY. `pdf` isn't called for a text file. No error has a `__cause__`, and none holds the name.
- ".PDF" and ".Csv" work. A blank page between two others is kept as "". `cut` comes from `pdf` or from `split`.
- UTF-8 with and without its mark, UTF-16 of both kinds, and the Windows-1252 bytes for "caf\xe9" are read right.

## Read only these
- `cat src/aiplatform/chat_files/extract.py`
- `sed -n '/^class PdfError/,/^def pages_of/p' src/aiplatform/chat_files/pdf_child.py`
- `sed -n '/^def clean/,/^    """$/p;/^def aimed_at_assistant/,/^    """$/p' src/aiplatform/web_lookup/screen.py`

## Boundaries
Only the listed paths. Docstrings, signatures and UPPERCASE names that exist stay as they are unless a step above names them; tests/aiplatform/test_factory_contracts.py pins them and is never edited. Delete `_not_written` and its NoReturn import once no stub in the file is left, change "Queue task ... writes the bodies; the docstrings" in the module docstring to "The docstrings", and drop the `# noqa: DOC502` marks that are no longer needed. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. Never put a file's words or its name in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
All checks pass.
