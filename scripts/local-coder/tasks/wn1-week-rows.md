---
id: wn1-week-rows
kind: feature
risk: R2
priority: 9
steps: 55
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - tests/aiplatform/test_wn1_week_rows.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn1_week_rows.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn1_week_rows.py
  - ruff format --check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn1_week_rows.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/weekly_numbers.py
---
# Weekly numbers: read the rows

## Goal
Write the bodies of `tail_rows` and `week_rows` in scripts/local-coder/weekly_numbers.py, exactly as their docstrings say. Open the file with `os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)` and check `stat.S_ISREG`. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_wn1_week_rows.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import weekly_numbers`.
- `tail_rows`: three objects come back in order; a broken line, a list and a number are skipped, and so is a line that isn't UTF-8. With MAX_BYTES patched to cut inside the first line, that line is gone and the rest is there; when the cut falls exactly between two lines, dropping one good line is fine. No file, a folder and a symbolic link: [].
- `week_rows`: a time at `start` is in, one at `end` is out, one with another zone is compared as the same moment, and "Z" works. A missing key, a number, "soon" and a time without a zone are left out. The input list is unchanged.

## Read only these
- `sed -n '/^MAX_BYTES/,/^def numbers/p' scripts/local-coder/weekly_numbers.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
