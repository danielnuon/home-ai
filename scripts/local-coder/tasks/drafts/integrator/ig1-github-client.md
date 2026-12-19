---
id: ig1-github-client
kind: feature
priority: 35
steps: 90
minutes: 60
data_class: public
risk: R2
depends_on: []
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_factory_github_client.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_github_client.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_client.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_client.py
---
# GitHub client: stub the `GitHub` class

## Goal
Write the bodies of the `GitHub` class methods in `scripts/local-coder/github_client.py`.
The transport is injected so tests pass a fake. Queue tasks gh1-gh3 write the bodies;
the docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
Create ``tests/aiplatform/test_factory_github_client.py`` with the tests below.

## Read only these
- `sed -n '/^class GitHub/,/^def _not_written/p' scripts/local-coder/github_client.py` (the class and its methods).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  ``tests/aiplatform/test_factory_contracts.py``). In each method you write, remove only the
  ``_ = (...)`` and ``_not_written(...)`` lines. Keep ``_not_written`` itself while another
  method in the class still calls it; the task that writes the last body deletes it.
- Standard library plus ``requests`` (already in ``pyproject.toml``). No network in tests.
- The transport signature is ``(method, path, body) -> (status, json)``.

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
gh = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = gh
_SPEC.loader.exec_module(gh)
```

## Tests to write
Build a fake transport that returns pre-built JSON. 1. ``open_pr("feature-x", "Add feature", "body")``
   returns 42 when the transport returns ``(201, {"number": 42})``.
2. ``open_pr`` returns an existing PR number (7) when the transport returns ``(200, {"number": 7})``
   for the first call (already open).
3. ``pr_files(42)`` returns ``["src/a.py", "tests/test_a.py"]`` from a single-page response.
4. ``pr_files`` paginates: two pages of 100 files each returns 200 file paths.
5. ``check_state("abc123", "ci")`` returns ``"success"`` from a check-runs response with
   one check named ``"ci"`` with state ``"success"``.
6. ``check_state("abc123")`` returns ``"missing"`` when no check named ``"ci"`` exists.
7. ``merge(42, "def456")`` returns ``"merged_sha"`` from a squash-merge response.
8. ``merge`` raises ``RuntimeError`` on 405 status.
9. ``merge`` raises ``RuntimeError`` on 409 status.
10. ``main_sha()`` returns ``"main_sha_val"`` from the refs/heads/main response.

## Done when
Every command under `checks` passes.
