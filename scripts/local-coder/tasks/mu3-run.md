---
id: mu3-run
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [mu2-mutants]
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_factory_mutate_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_mutate_run.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_run.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutate_run.py
---
# Mutation gate: write `run`

## Goal
Write the bodies of `run` in `scripts/local-coder/mutate.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `main` as it is.
Create `tests/aiplatform/test_factory_mutate_run.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/mutate.py` (constants and dataclasses).
- `sed -n '/^def run(/,/^def main(/p' scripts/local-coder/mutate.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Use `subprocess.run(list(test_cmd), cwd=repo, env=..., capture_output=True, timeout=timeout_s, check=False)`.
- Restore with `write_bytes(original)` in `finally`.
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
Use `tmp_path` as `repo`; write `m.py` with `def f(a):\n    return a + 1\n` and build mutants with `mut.mutants`.
1. The command `[sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import m; assert m.f(1) == 2"]` kills every mutant: `killed == total == 3`, `survived == ()`.
2. A command that always exits 0 (`[sys.executable, "-c", "pass"]`) leaves every mutant survived.
3. A command that sleeps 5 s with `timeout_s=1` counts each mutant killed and in `timed_out`.
4. After any run the file's bytes equal the original (check with `read_bytes`).
5. If the command list names a missing program (raises `FileNotFoundError` from subprocess), the file is still restored and the error propagates.
6. A mutant whose path doesn't exist raises `FileNotFoundError`.
7. The child sees `PYTHONDONTWRITEBYTECODE=1` (command writes `os.environ.get(...)` to a file you read back).
8. `run(tmp_path, [], cmd, 5)` gives `Report(0, 0, 0, ())`.

## Done when
Every command under `checks` passes.
