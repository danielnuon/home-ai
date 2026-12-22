---
id: ig38-main-rules-read
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [ig36t-guard-fixture]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_ig38_main_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_ig38_main_rules.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_ig38_main_rules.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_ig38_main_rules.py
---
# Read the protected list from main through the GitHub client

## Goal
Add one private method to class `GitHub` in scripts/local-coder/github_client.py, after `main_sha`: `_main_patterns(self, base: str) -> list[str]`. It returns the protected-path patterns of commit `base`.
- Add `import base64`, and `import diffcheck` below the standard imports. Add private constants `_RULES_PATH = "config/factory/protected_paths.txt"` and `_RULES_MAX = 65536`.
- `data = self._request("GET", f"/repos/{self.repo}/contents/{_RULES_PATH}?ref={_sha(base)}", None, 200)`.
- Raise `GitHubError(200, "invalid protected path list")` unless all hold: `type` is "file", `path` equals `_RULES_PATH`, `encoding` is "base64", `type(size) is int` (a bool is refused) with 0 < size <= `_RULES_MAX`, and `content` is a str.
- Decode with `base64.b64decode(content.replace("\n", ""), validate=True)` (GitHub wraps the text in lines), then UTF-8, then `diffcheck.load_patterns`. All three signal bad input with ValueError or a subclass: raise the same GitHubError `from None`.
- Raise the same GitHubError when the decoded byte length is not `size`, or when there are no patterns.
Do not call it from `merge` yet; the next task does.

Create tests/aiplatform/test_ig38_main_rules.py. Import `Remote`, `client`, `BASE` and `ghc` from tests/aiplatform/test_remote_merge_guard.py (`from tests.aiplatform.test_remote_merge_guard import ...`). Tests:
- Rules b"config/\nMakefile\n" give ["config/", "Makefile"], with one call, a GET whose URL ends with `?ref=` + BASE.
- `remote.policy` with the base64 text broken by a newline every 4 characters still decodes.
- Rules of exactly 65536 bytes ("a/\n" then "#" repeated) work; 65537 bytes raise.
- Raises for: rules b"", b"# only\n", b"**", b"../x", b"\xff"; and a valid policy dict with one change each: type "symlink", path "x", encoding "utf8", content "!!!!", content None, size True, size one too large.

## Read only these
- `sed -n 14,56p scripts/local-coder/github_client.py`
- `sed -n 160,226p scripts/local-coder/github_client.py`
- `sed -n 374,386p scripts/local-coder/github_client.py`
- `sed -n 1,90p tests/aiplatform/test_remote_merge_guard.py`

## Boundaries
Only the listed paths. Standard library only. No network, no real token, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py. Keep every existing public docstring, signature and constant: they are pinned. New names start with `_` unless this spec says otherwise. No error message may hold the token or a response body.

## Done when
All checks pass.
