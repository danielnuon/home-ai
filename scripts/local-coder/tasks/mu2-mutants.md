---
id: mu2-mutants
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [mu1-changed-lines]
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_factory_mutants.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_mutants.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutants.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_factory_mutants.py
---
# Mutation gate: write `mutants`

## Goal
Write the bodies of `mutants` in `scripts/local-coder/mutate.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `run` and `main` as they are.
Create `tests/aiplatform/test_factory_mutants.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/mutate.py` (constants and dataclasses).
- `sed -n '/^def mutants(/,/^def run(/p' scripts/local-coder/mutate.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Make each mutant on a fresh `ast.parse(source)`: walk to the n-th matching node, change it, then `ast.unparse`. Never mutate a tree you reuse.
- Docstring test: the node is the `value` of an `ast.Expr` that is `body[0]` of a Module, ClassDef, FunctionDef or AsyncFunctionDef.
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
1. `"def f(a, b):\n    return a < b\n"` with `lines={2}` gives exactly two mutants: first `return` (the `Return` node is at col 4; `after == "return None"`), then `compare` at col 11 (`Lt` -> `GtE`, source contains `a >= b`).
2. `x = a and b` gives one `bool` mutant with `or`.
3. `y = a + 1` gives an `arith` (`a - 1`) and a `const` (`a + 2`) mutant.
4. `z = a % 2`: no arith mutant (Mod isn't in ARITH_SWAPS), one const mutant.
5. `flag = True` -> `False`; `s = "x"` -> `""`; `s = ""` -> `"x"`; `n = None` and `f = 1.5`: no mutant.
6. A function docstring is not mutated; a string assigned in the body is.
7. `return None` and bare `return` give no `return` mutant.
8. Only lines in `lines` are mutated: same source with `lines={1}` vs `{2}` differ.
9. `a < b < c` gives two compare mutants, each changing one operator.
10. Unparseable source gives `[]`; 300 `x{i} = {i}` lines give exactly `MAX_MUTANTS` mutants, sorted by line.
Property test (Hypothesis, `max_examples=100`): for integers `n` in 0..10_000, `mutants("p.py", f"v = {n}\n", {1})` has one `const` mutant whose source executes to `v == n + 1`.

## Done when
Every command under `checks` passes.
