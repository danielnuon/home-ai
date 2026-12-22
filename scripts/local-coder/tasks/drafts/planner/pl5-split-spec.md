---
id: pl5-split-spec
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [pl4-plan-spec]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_factory_repo_map_split_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_repo_map_split_spec.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_split_spec.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_split_spec.py
---
# Planner: write `split_spec` function

## Goal
Write the body of `split_spec(spec_text, reason)` in `scripts/local-coder/repo_map.py` exactly
as its docstring says. This splits a failed spec into two with `replaces:`. Create
`tests/aiplatform/test_factory_repo_map_split_spec.py` with the tests below.

## Read only these
- `sed -n '/^def split_spec(/,/^$/p' scripts/local-coder/repo_map.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass. In the function you write,
  remove only the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while
  another function in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- Parse the original spec's front matter to extract the task id.
- The output includes the original front matter with `replaces:` set to the original task id.
- The body describes the two halves of the split.
- The output ends with one newline.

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
1. `split_spec("---\nid: pl-orig\n---\n# Body", "too complex")` returns a string containing
   `id: pl-orig`, `replaces: pl-orig`, and the reason.
2. The output ends with exactly one newline.
3. The original front matter keys are preserved.
4. The body contains the reason for splitting.
5. A spec with no front matter still produces a valid output.

## Done when
Every command under `checks` passes.
