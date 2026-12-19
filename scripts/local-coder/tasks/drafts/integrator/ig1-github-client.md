---
id: ig1-github-client
kind: feature
risk: R2
priority: 30
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_factory_github_pr.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_github_pr.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_pr.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_pr.py
---
# Integrator client: `open_pr`, `pr_head`, `pr_files`

## Goal
Write the bodies of `GitHub.open_pr`, `GitHub.pr_head` and `GitHub.pr_files` in `scripts/local-coder/github_client.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `check_state`, `merge`, `main_sha`, `urllib_transport` and `token_from_keychain` alone.
Create `tests/aiplatform/test_factory_github_pr.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/github_client.py` (constants and dataclasses).
- `sed -n '/^class GitHub:/,/^    def check_state(/p' scripts/local-coder/github_client.py` (the class and the methods you write).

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
- Write one private `_request(method, path, body, expect)` helper that builds the URL and headers, calls the transport and raises `GitHubError` on another status. Never put the token in an error message.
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
1. `open_pr("local/x", "T", "B")` when the list call returns `(200, [])`: sends `GET .../repos/o/r/pulls?state=open&head=o:local/x`, then `POST .../repos/o/r/pulls` with body `{"head": "local/x", "base": "main", "title": "T", "body": "B"}`; `(201, {"number": 42})` gives 42.
2. The list call returning `(200, [{"number": 7}])` gives 7 and makes no POST.
3. Every request carries `Authorization: Bearer tok`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`.
4. `pr_head(5)` with `(200, {"head": {"sha": "a" * 40}})` gives `"a" * 40`.
5. `pr_files(5)`: one page of 2 entries gives both filenames and makes exactly one call with `per_page=100&page=1`.
6. A renamed entry `{"filename": "b.py", "previous_filename": "a.py"}` gives both paths (`"b.py"` then `"a.py"`).
7. Pages of 100, 100 and 3 give 203 paths in 3 calls; 31 full pages stop after `MAX_PAGES` calls.
8. A status other than expected (404 on `pr_head`) raises `GitHubError` with `.status == 404`, and `"tok"` is not in `str(err)`.

## Done when
Every command under `checks` passes.
