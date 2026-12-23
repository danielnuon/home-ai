---
id: ig38a-main-patterns
kind: feature
risk: R2
priority: 5
steps: 50
minutes: 35
data_class: public
depends_on: [ig36t-guard-fixture]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_factory_github_merge.py
  - tests/aiplatform/test_factory_github_pr.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_github_merge.py
  - python -m pytest -q tests/aiplatform/test_factory_github_pr.py
  - python -m pytest -q tests/aiplatform/test_factory_contracts.py
  - python -c "import sys; sys.path.insert(0, 'scripts/local-coder'); import github_client; github_client.GitHub._main_patterns"
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_github_pr.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_github_pr.py
---
# Read the protected list from main through the GitHub client

## Goal
Add one private method to class `GitHub` in scripts/local-coder/github_client.py. The next task writes its tests, so do not add tests here.
1. Imports: `import base64` on its own line directly above `import json`. `import diffcheck` alone after `from urllib.parse import quote, urlsplit`, with one blank line before and after it. This order passes ruff.
2. Below the line that starts with `_MAX_BYTES`, add `_RULES_PATH = "config/factory/protected_paths.txt"` and `_RULES_MAX = 65536`.
3. Directly after the method `main_sha`, add `def _main_patterns(self, base: str) -> list[str]:` with the one-line docstring `"""Read the protected path patterns of commit base."""`. It does this:
   - `data = self._request("GET", f"/repos/{self.repo}/contents/{_RULES_PATH}?ref={_sha(base)}", None, 200)`.
   - Read `size` and `content` with `data.get`. Raise `GitHubError(200, "invalid protected path list")` unless all hold: `type` is "file", `path` equals `_RULES_PATH`, `encoding` is "base64", `type(size) is int` (this refuses True), 0 < size <= `_RULES_MAX`, and `content` is a str.
   - In a `try`: `raw = base64.b64decode(content.replace("\n", ""), validate=True)` (GitHub wraps the text in lines), then `patterns = diffcheck.load_patterns(raw.decode("utf-8"))`. On `except ValueError`, raise the same GitHubError `from None`. ValueError covers bad base64, bad UTF-8 and a refused pattern.
   - Raise the same GitHubError when `len(raw) != size` or `patterns` is empty. Then return `patterns`.
4. The new import needs the script folder on the path. In tests/aiplatform/test_factory_github_merge.py and tests/aiplatform/test_factory_github_pr.py, directly after the line that starts with `_PATH =`, add `sys.path.insert(0, str(_PATH.parent))`. Change nothing else in those two files.

Do not call `_main_patterns` from `merge`; a later task does.

## Read only these
- `sed -n 12,24p scripts/local-coder/github_client.py`
- `grep -n '^_MAX_BYTES' scripts/local-coder/github_client.py`
- `sed -n '/    def main_sha(/,/^def _review_target/p' scripts/local-coder/github_client.py`
- `sed -n 1,16p tests/aiplatform/test_factory_github_merge.py`
- `sed -n 1,16p tests/aiplatform/test_factory_github_pr.py`

## Boundaries
Only the listed paths. Standard library only. No network. Keep every existing docstring, signature and constant: they are pinned. No error message may hold the token or a response body.

## Done when
All checks pass.
