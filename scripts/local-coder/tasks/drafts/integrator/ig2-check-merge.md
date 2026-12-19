---
id: ig2-check-merge
kind: feature
risk: R2
priority: 30
steps: 80
minutes: 50
data_class: public
depends_on: [ig1-github-client]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_factory_github_merge.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py
---
# Integrator client: `check_state`, `merge`, `main_sha`

## Goal
Write the bodies of `GitHub.check_state`, `GitHub.merge` and `GitHub.main_sha` in `scripts/local-coder/github_client.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last queue-written body in the file, so also delete the `_not_written` function and the `NoReturn` import if nothing else calls it. `urllib_transport` and `token_from_keychain` keep calling `_not_written("claude")`, so `_not_written` stays.
Create `tests/aiplatform/test_factory_github_merge.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/github_client.py` (constants and dataclasses).
- `sed -n '/^    def _request(/,/^    def open_pr(/p;/^    def check_state(/,$p' scripts/local-coder/github_client.py` (the helper you use and the methods you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only (plus `hypothesis` in tests). No network, no new files other than the test file.
- Never edit `tests/aiplatform/test_factory_contracts.py`. If it fails, you changed a docstring,
  signature, constant or dataclass by accident: undo that change. Removing `_not_written` and the
  `NoReturn` import does not change the pinned contract.
- Read only the line ranges listed below; never `cat` a whole module or test file.
- Tests use a fake transport: a class whose `__call__(method, url, body, headers)` pops the next `(status, json)` from a list and records each call, so tests assert the exact method and URL sent.
- Use the `_request` helper ig1 wrote.
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)
```

## Tests to write
1. `check_state("s")` sends `GET .../commits/s/check-runs?check_name=ci&per_page=100`.
2. No runs (`{"check_runs": []}`) gives `"missing"`; runs named other than `ci` are ignored.
3. Two `ci` runs: id 1 completed/failure and id 2 completed/success gives `"success"`; reversed ids give `"failure"`.
4. Status `in_progress` gives `"pending"`; conclusions `skipped`, `neutral`, `cancelled`, `timed_out` each give `"failure"`.
5. `merge(9, "c" * 40)` sends `PUT .../pulls/9/merge` with `{"sha": "c" * 40, "merge_method": "squash"}` and returns the response's `sha`.
6. `merge` answered 409 raises `GitHubError` with status 409; 405 likewise.
7. `main_sha()` sends `GET .../git/ref/heads/main` and returns `object.sha`.

## Done when
Every command under `checks` passes.
