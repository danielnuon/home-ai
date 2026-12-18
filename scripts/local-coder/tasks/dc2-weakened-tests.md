---
id: dc2-weakened-tests
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [dc1-parse-diff]
allowed_paths:
  - scripts/local-coder/diffcheck.py
  - tests/aiplatform/test_factory_weakened.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_weakened.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_weakened.py
  - ruff format --check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_weakened.py
---
# Diff guards: write `weakened_tests`

## Goal
Write the bodies of `weakened_tests` in `scripts/local-coder/diffcheck.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `load_patterns`, `protected_hits` and `red_ok` as they are.
Create `tests/aiplatform/test_factory_weakened.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/diffcheck.py` (constants and dataclasses).
- `sed -n '/^def weakened_tests(/,/^def load_patterns(/p' scripts/local-coder/diffcheck.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Build `FileDiff` values directly in the tests (no need for diff text).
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
1. Deleting `tests/test_a.py` gives `["deletes test file tests/test_a.py"]`.
2. Removing `def test_one(` from an existing test file gives `"removes test test_one in tests/test_a.py"`; also for `async def test_two(`.
3. Removing and re-adding `def test_one(` (a rename of its body only) gives nothing.
4. An existing test file that loses 3 `assert ` lines and gains 1 gives `"removes 2 assertions in tests/test_a.py"`; losing 1 and gaining 2 gives nothing; `self.assertEqual` lines count.
5. A created test file losing nothing but adding `@pytest.mark.skip` on line 4 gives `"adds pytest.mark.skip in tests/test_new.py:4"`.
6. A source file gaining `# pragma: no cover` is reported (markers apply in any file).
7. Removed asserts in a non-test file (`src/a.py`) are not reported.
8. Problems come in diff order; a clean diff gives `[]`.

## Done when
Every command under `checks` passes.
