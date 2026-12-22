---
id: pl4-plan-spec
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [pl3-requirements-spec]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_factory_repo_map_plan_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_repo_map_plan_spec.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_plan_spec.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_plan_spec.py
---
# Planner: write `plan_spec` function

## Goal
Write the body of `plan_spec(request_id, requirements_text, map_text)` in
`scripts/local-coder/repo_map.py` exactly as its docstring says. This builds a queue spec for
a `job: plan` task that writes `plan.md`. Create
`tests/aiplatform/test_factory_repo_map_plan_spec.py` with the tests below.

## Read only these
- `sed -n '/^def plan_spec(/,/^def split_spec(/p' scripts/local-coder/repo_map.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass. In the function you write,
  remove only the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while
  another function in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- The spec front matter includes: `id`, `job: plan`, `persona: arc-1-blueprint`, `allowed_paths`
  with `plan.md` and the spec file itself, and `checks` with the test file and ruff.
- The body includes the requirements text, the repo map, and instructions for the planner.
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
1. `plan_spec("req-1", "Requirements text", "Map text")` returns a string containing
   `id: pl4-req-1`, `job: plan`, `persona: arc-1-blueprint`, and both texts.
2. The output ends with exactly one newline.
3. The front matter keys appear in the correct order.
4. Multi-line requirements and map texts are included verbatim in the body.
5. The allowed_paths includes `plan.md` and the spec file.

## Done when
Every command under `checks` passes.
