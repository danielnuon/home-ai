---
id: dc3-protected-paths
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [dc2-weakened-tests]
allowed_paths:
  - scripts/local-coder/diffcheck.py
  - tests/aiplatform/test_factory_protected.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_protected.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_protected.py
  - ruff format --check scripts/local-coder/diffcheck.py tests/aiplatform/test_factory_protected.py
---
# Diff guards: write `load_patterns` and `protected_hits`

## Goal
Write the bodies of `load_patterns` and `protected_hits` in `scripts/local-coder/diffcheck.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `red_ok` as it is.
Create `tests/aiplatform/test_factory_protected.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/diffcheck.py` (constants and dataclasses).
- `sed -n '/^def load_patterns(/,/^def red_ok(/p' scripts/local-coder/diffcheck.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Line numbers in the `ValueError` message are 1-based, e.g. `"line 3: refused pattern '/etc'"`.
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
1. `"# c\n\nsrc/aiplatform/approval_gate/\n  .github/  \nMakefile\nMakefile\n"` gives `["src/aiplatform/approval_gate/", ".github/", "Makefile"]`.
2. `"/etc/x"`, `"a/../b"`, `"a\\b"`, `"*"` and `"**"` each raise `ValueError` naming the line.
3. `protected_hits(["src/aiplatform/approval_gate/x.py", "src/b.py"], ["src/aiplatform/approval_gate/"])` gives the first path only.
4. `"Makefile"` covers `Makefile` but not `Makefile.local` or `sub/Makefile`.
5. `"tests/aiplatform/test_*_interfaces.py"` covers `tests/aiplatform/test_phase11_interfaces.py`.
6. Case-insensitive: `"Personas/"` covers `personas/a.md` and `".GitHub/"` covers `.github/ci.yml`.
7. Output is sorted with duplicates removed; no patterns gives `[]`.

## Done when
Every command under `checks` passes.
