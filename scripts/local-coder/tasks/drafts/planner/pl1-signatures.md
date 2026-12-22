---
id: pl1-signatures
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: []
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_factory_repo_map_signatures.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_repo_map_signatures.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_signatures.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_signatures.py
---
# Planner: write `signatures` function

## Goal
Write the body of `signatures(path_text, path)` in `scripts/local-coder/repo_map.py` exactly as
its docstring says. This collects every top-level and class-level `def`/`class` line with its
first docstring line from the AST. Create
`tests/aiplatform/test_factory_repo_map_signatures.py` with the tests below.

## Read only these
- `sed -n '/^def signatures(/,/^def repo_map(/p' scripts/local-coder/repo_map.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass. In the function you write,
  remove only the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while
  another function in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Parse with `ast.parse(path_text)`. Walk top-level nodes and class body nodes.
- For each `def` or `class`, build the line: `"def name(...):  # first doc line"` or
  `"class Name:  # first doc line"`. If no docstring, use `"def name(...):"` or `"class Name:"`.
- The first docstring line is the first element of the `ast.get_docstring()` result, stripped.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "repo_map.py"
_SPEC = importlib.util.spec_from_file_location("repo_map_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rm = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rm
_SPEC.loader.exec_module(rm)
```

## Tests to write
1. A file with `def foo():\n    """Hello."""` returns `["def foo():  # Hello."]`.
2. A file with `class Bar:\n    """World."""` returns `["class Bar:  # World."]`.
3. A file with `def baz():` (no docstring) returns `["def baz():"]`.
4. A file with a top-level `def` and a class-level `def` both appear.
5. A file with two top-level `def`s returns both in order.
6. A file with a class containing two `def`s returns all three (class + two defs).
7. `SyntaxError` is raised for invalid Python source.
8. A file with `def foo():\n    """First line.\n    Second line."""` uses only the first line.
9. A file with `class Foo:\n    pass` (no docstring) returns `["class Foo:"]`.
10. A file with `def foo():\n    """  spaced  """` preserves the stripped docstring.

## Done when
Every command under `checks` passes.
