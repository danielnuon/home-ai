---
id: mu1-changed-lines
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_factory_mutate_lines.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_mutate_lines.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_lines.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_lines.py
---
# Mutation gate: write `changed_lines` and `score`

## Goal
Write the bodies of `changed_lines` and `score` in `scripts/local-coder/mutate.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `mutants`, `run` and `main` as they are (tasks mu2-mu4 write them).
Create `tests/aiplatform/test_factory_mutate_lines.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/mutate.py` (constants and dataclasses).
- `sed -n '/^def changed_lines(/,/^def mutants(/p' scripts/local-coder/mutate.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Parse the hunk header with `re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)`.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)
```

## Tests to write
Build diffs as plain strings in the test. 1. A new file `src/a.py` with 3 added lines gives `{"src/a.py": {1, 2, 3}}`.
2. A hunk `@@ -10,3 +10,4 @@` with context, `+`, context, `-`, context lines gives the right numbers (context advances, `-` doesn't).
3. Two hunks in one file: numbering restarts at each header.
4. `tests/test_a.py` and `README.md` are left out; `scripts/x.py` is kept.
5. A deleted file (`+++ /dev/null`) is left out.
6. `\ No newline at end of file` doesn't shift numbers.
7. A file with only removed lines is left out; an empty diff gives `{}`.
8. `score(8, 10) == 0.8`, `score(2, 3) == 0.667`, `score(0, 0) == 1.0`.
9. `score(-1, 3)`, `score(1, -1)` and `score(4, 3)` raise `ValueError`.

## Done when
Every command under `checks` passes.
