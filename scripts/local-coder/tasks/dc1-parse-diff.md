---
id: dc1-parse-diff
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/diffcheck.py
  - tests/aiplatform/test_factory_parse_diff.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_parse_diff.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_parse_diff.py
  - ruff format --check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_parse_diff.py
---
# Diff guards: write `parse_diff` and `is_test_file`

## Goal
Write the bodies of `parse_diff` and `is_test_file` in `scripts/local-coder/diffcheck.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave the other functions as they are (tasks dc2-dc4).
Create `tests/aiplatform/test_factory_parse_diff.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/diffcheck.py` (constants and dataclasses).
- `sed -n '/^def parse_diff(/,/^def weakened_tests(/p' scripts/local-coder/diffcheck.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Hunk header regex as in mutate: `@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@`.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)
```

## Tests to write
1. One modified file: path, `created=False`, `deleted=False`, `added` with correct line numbers, `removed` texts without `-`.
2. A created file (`--- /dev/null`) has `created=True`; a deleted one (`+++ /dev/null`) has `deleted=True` and its old path.
3. Two files keep diff order.
4. A mode-change-only file (headers, no hunks) appears with empty tuples.
5. `\ No newline at end of file` is ignored; text before the first `diff --git` is ignored; `""` gives `[]`.
6. `is_test_file`: `tests/x.py`, `tests/a/b.txt`, `src/test_x.py`, `scripts/local-coder/test_q.py` are True; `src/contest.py`, `src/test_x.txt`, `testsx/a.py` are False.

## Done when
Every command under `checks` passes.
