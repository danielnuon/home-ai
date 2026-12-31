---
id: af1-f1
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af1t-extract-tests]
allowed_paths:
  - src/aiplatform/chat_files/extract.py
  - tests/aiplatform/test_af1f_extract_faults.py
checks:
  - python -m pytest -q tests/aiplatform/test_af1f_extract_faults.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_af1_extract.py tests/aiplatform/test_af1t_extract_edges.py
  - ruff check src/aiplatform/chat_files/extract.py tests/aiplatform/test_af1f_extract_faults.py
  - ruff format --check src/aiplatform/chat_files/extract.py tests/aiplatform/test_af1f_extract_faults.py
  - mypy --follow-imports=silent src/aiplatform/chat_files/extract.py
  - pydoclint src/aiplatform/chat_files/extract.py
---
# Files in chat: three faults in extract

## Goal
`extract.py` breaks its docstrings in three places. Fix them:
1. `split` loses the newline between two pieces. A piece must end **after** the last `\n`: append `text[start : last_nl + 1]`, and test `last_nl >= start`.
2. `_handle_pdf` and `_handle_text` use `data[:1024].startswith(b"%PDF-")`. The mark may stand anywhere in the first 1,024 bytes: use `b"%PDF-" in data[:1024]`.
3. `_handle_pdf` drops what `pdf` says about the cut and always gives `cut=False`. Pass its second value on.

## Tests
Create tests/aiplatform/test_af1f_extract_faults.py. `pdf` is a made-up function; never read a real PDF.
- `split("ab\n" * 8000)`: two pieces, the first ends with `\n`, and joined they are the text again.
- `split("\n" + "a" * 25000)` joined is the text again, and no piece is longer than PAGE_CHARS.
- A Hypothesis property (`max_examples=100`, `deadline=None`): for a list of at most 20 lines, each a letter times 0 to 9,000, joined with `\n`, the pieces joined are the text and none is empty or longer than PAGE_CHARS.
- `b"junk\n%PDF-1.4"` as `a.pdf` is read; the same bytes as `a.txt` are WRONG_KIND.
- `b"x" * 1019 + b"%PDF-"` as `a.pdf` is read; with 1,020 it is UNREADABLE.
- `pdf` that returns `(("hi",), True)`: `cut` is True; with False it is False.

## Read only these
- `sed -n '/^def split/,/^def _decoded/p' src/aiplatform/chat_files/extract.py`
- `sed -n '/^def _handle_pdf/,/^def extract/p' src/aiplatform/chat_files/extract.py`

## Boundaries
Only the two listed paths. Change nothing the goal doesn't name; keep every docstring. No network, no new packages, only made-up values.

## Done when
All checks pass.
