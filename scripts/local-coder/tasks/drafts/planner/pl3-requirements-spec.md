---
id: pl3-requirements-spec
kind: feature
priority: 35
steps: 40
minutes: 25
data_class: public
depends_on: [pl2-repo-map]
allowed_paths:
  - scripts/local-coder/repo_map.py
  - tests/aiplatform/test_factory_repo_map_requirements_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_repo_map_requirements_spec.py
  - ruff check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_requirements_spec.py
  - ruff format --check scripts/local-coder/repo_map.py tests/aiplatform/test_factory_repo_map_requirements_spec.py
---
# Planner: write `requirements_spec` function

## Goal
Write the body of `requirements_spec(request_id, request_text)` in
`scripts/local-coder/repo_map.py` exactly as its docstring says. This builds a queue spec for
a `job: plan` task that writes `requirements.md`. Create
`tests/aiplatform/test_factory_repo_map_requirements_spec.py` with the tests below.

## Read only these
- `sed -n '/^def requirements_spec(/,/^def plan_spec(/p' scripts/local-coder/repo_map.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass. In the function you write,
  remove only the `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while
  another function in the file still calls it.
- Standard library only. No network, no new files other than the test file.
- The spec front matter includes: `id`, `job: plan`, `persona: prd-1-roadmap`, `allowed_paths`
  with `requirements.md` and the spec file itself, and `checks` with the test file and ruff.
- The body includes the request text and instructions for the planner.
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
1. `requirements_spec("req-1", "Build a login page")` returns a string containing
   `id: pl3-req-1`, `job: plan`, `persona: prd-1-roadmap`, and the request text.
2. The output ends with exactly one newline.
3. The front matter keys appear in the correct order.
4. A request with multi-line text is included verbatim in the body.
5. The allowed_paths includes `requirements.md` and the spec file.

## Done when
Every command under `checks` passes.
