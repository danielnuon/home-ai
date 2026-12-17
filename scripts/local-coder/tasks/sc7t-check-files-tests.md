---
id: sc7t-check-files-tests
kind: test
priority: 82
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_slop_check_files.py
checks:
  - python -m pytest -q tests/aiplatform/test_slop_check_files.py
  - ruff check tests/aiplatform/test_slop_check_files.py
  - ruff format --check tests/aiplatform/test_slop_check_files.py
  - python -m pytest -q tests/aiplatform/test_phase11_interfaces.py
---
# Tests for the slop check's check_source and check_files

## Goal
Claude wrote `check_source and check_files` in `src/aiplatform/development/slop_check.py` (the slop check is kept
as a queue check by spec v2). Write its tests in a new file `tests/aiplatform/test_slop_check_files.py`.

## How to work
- Read ONLY the docstring(s): `grep -n "def check_source" src/aiplatform/development/slop_check.py`
  and read 25 lines from each hit with `sed -n`. Also read `sed -n 15,60p` of the same file
  (RULES and constants). Do not read other files.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests
Import from `aiplatform.development.slop_check`.
1. `check_source` on a source with a broad except whose line also has `# TODO fix` gives the
   `todo-without-id` finding before the `broad-except` one (same line, RULES order).
2. Findings from different lines come back in line order.
3. `check_files({"b.py": <one broad except>, "a.py": "def (", "c.txt": "x"})` returns exactly
   `["a.py:0: parse: does not parse", "b.py:3: broad-except: except Exception:"]` (build the
   b.py source so the except is on line 3).
4. Paths are sorted; non-`.py` files are skipped; an empty mapping gives `[]`.
5. A clean file gives no lines.
6. `check_source("def (")` raises ValueError.

