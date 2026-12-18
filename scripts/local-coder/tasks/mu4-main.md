---
id: mu4-main
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [mu3-run]
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_factory_mutate_main.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_mutate_main.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_main.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_main.py
---
# Mutation gate: write `main`

## Goal
Write the bodies of `main` in `scripts/local-coder/mutate.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last bodies in the file, so also delete the `_not_written` function and the `NoReturn` import.
Create `tests/aiplatform/test_factory_mutate_main.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/mutate.py` (constants and dataclasses).
- `sed -n '/^def main(/,$p' scripts/local-coder/mutate.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- `argparse` with `--repo`, `--diff`, `--tests`, `--min` (float, default `DEFAULT_MIN_SCORE`), `--timeout` (int, default `MUTANT_TIMEOUT_S`), `--out`; all of `--repo --diff --tests --out` required.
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
Set up `tmp_path/repo/src/m.py` with `def f(a):\n    return a + 1\n` and a diff file that adds both lines as the new file `src/m.py`. Killing test command (build it with `shlex.join`): `[sys.executable, "-c", "import sys; sys.path.insert(0, 'src'); import m; assert m.f(1) == 2"]`.
1. A killing test command gives exit 0 and a report with `passed: true`, `score: 1.0`, `survived: []`.
2. A command that always passes gives exit 1, `score: 0.0`, and every survivor listed with `path`, `line`, `kind`, `before`, `after`.
3. `--min 0.0` with the always-passing command gives exit 0.
4. A diff that only touches `tests/` gives `total: 0`, `score: 1.0`, exit 0.
5. The report is valid JSON with exactly the keys in the docstring.
6. Missing `--out` exits with argparse's `SystemExit(2)`.

## Done when
Every command under `checks` passes.
